"""Er sucht der Tafel selbst einen Platz: nichts Wichtiges zudecken, sonst der andere Bildschirm, sonst kleiner am Rand; und dann ruhig stehen bleiben.
Acht ganze Bildschirme im Browser: test_tafelwahl_seite.py."""
import time
from types import SimpleNamespace as N

import numpy as np
import pytest

import attrappen as at
from dirigent import tafelwahl as tw
from dirigent.koordinaten import Abbild
from dirigent.platz import ordne
from dirigent.tafel import bereite
from dirigent.werkzeuge import EIGENE_NAMEN
from test_kern import bau

LISTE = {"form": "liste", "text": "Merke", "eintraege": ["eins", "zwei", "drei"]}
NETZ = {"form": "netz", "knoten": [{"id": str(i), "text": f"Teil {i}"} for i in range(5)], "kanten": [{"von": str(i), "nach": str(i + 1)} for i in range(4)]}
T = {"form": "tafel", "text": "Thema"}
A = Abbild.von(0, 0, 1920, 1080, max_tokens=1600)
B, H = A.bild_breite, A.bild_hoehe
ZWEI = ((0, 0, 1920, 1080), (1920, 0, 1920, 1080))


def fenster(l, o, r, u, titel="Bericht", prozess="winword.exe", **k): return N(hwnd=l + 7 * r, links=l, oben=o, rechts=r, unten=u, titel=titel, prozess=prozess, klein=False, **k)
def bild(r): return [v * B / 1920 for v in r]


def dicht(*flaechen):
    d = np.zeros((-(-H // tw.ZELLE), -(-B // tw.ZELLE)), np.float32)
    for r in flaechen:
        d[tw._zellen(bild(r), d.shape)] = 1
    return d


GANZ, LINKS, RECHTS = fenster(0, 0, 1920, 1040), fenster(0, 0, 960, 1040), fenster(960, 0, 1920, 1040, "Notizen", "notepad.exe")
VOLL = (300, 100, 1600, 1000)


def lege(sicht, formen=(NETZ,), sinn="", art="", bei=None, **k):
    w = tw.Wahl(sicht, sinn, bei, **k)
    t = ordne([dict(T), *(bereite(dict(f)) for f in formen)], B, H, fuss=74, art=art, wahl=w, zeigt=[bei] if bei else [])[0]
    return [t[k] * 1920 / B for k in ("x", "y", "x2", "y2")], w.wie, t


def trifft(a, b): return min(a[2], b[2]) - max(a[0], b[0]) > 2 and min(a[3], b[3]) - max(a[1], b[1]) > 2


# -- Was er auf dem Bild sieht ------------------------------------------------------------------------------------------------------------------
def test_text_ist_eine_flaeche_und_leeres_ist_leer():
    g = np.full(((H + 1) // 2, (B + 1) // 2), 250, np.int16)
    for y in range(60, 300, 10):
        g[y:y + 4, 40:300:3] = 30  # Zeilen mit Lücken
    d = tw.gefuellt(g)
    assert d.shape == (-(-H // 16), -(-B // 16))
    assert d[9:36, 6:36].min() == 1 and d[:, 42:].max() == 0 and d[42:].max() == 0
    nie = tw.gefuellt(np.random.default_rng(1).integers(0, 255, g.shape).astype(np.int16))
    assert nie.min() == 1


def test_das_vordere_fenster_zaehlt_mehr_als_das_dahinter_und_verdecktes_gar_nicht():
    s = tw.Sicht.von(A, [LINKS, GANZ], dicht((0, 0, 1920, 1080)))
    assert s.stoert(bild((100, 100, 800, 900))) == pytest.approx(1.0) and s.stoert(bild((1100, 100, 1800, 900))) == pytest.approx(0.42, abs=0.01)
    assert tw.Sicht.von(A, [], dicht()).stoert([0, 0, B, H]) == 0
    klein = fenster(0, 0, 1920, 1040)
    klein.klein = True
    assert tw.Sicht.von(A, [klein], None).stoert([0, 0, B, H]) == 0
    schwarz = tw.Sicht.von(A, [GANZ], dicht(), schwarz=[bild((0, 0, 900, 1000))])  # ein gesperrtes Fenster: Was darin steht, weiss er nicht, also ist es wichtig
    assert schwarz.stoert(bild((100, 100, 800, 900))) > 0.9 and schwarz.stoert(bild((1100, 100, 1800, 900))) < 0.1


# -- Wohin sie kommt ----------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("sinn", ["", "haupt", "nebenbei", "daneben"])
@pytest.mark.parametrize("formen", [(LISTE,), (NETZ,)])
def test_ist_daneben_platz_steht_sie_daneben(sinn, formen):
    for sicht, tabu in ((tw.Sicht.von(A, [LINKS], dicht((40, 60, 920, 1000))), (0, 0, 958, 1040)), (tw.Sicht.von(A, [GANZ], dicht((60, 60, 700, 1000))), (60, 60, 700, 1000))):
        r, wie, t = lege(sicht, formen, sinn)
        assert not trifft(r, tabu) and wie in ("frei", "kleiner") and t["gross"] >= 0.6, (r, wie)


def test_auf_dem_leeren_desktop_steht_sie_wie_immer():
    ohne = ordne([dict(T), bereite(dict(NETZ))], B, H, fuss=74)[0]
    _, wie, t = lege(tw.Sicht.von(A, [], dicht((0, 0, 200, 600)), maus=(960, 500)), sinn="haupt")
    assert wie == "frei" and all(t[k] == ohne[k] for k in ("x", "y", "x2", "y2", "groesse"))


def test_volle_seite_die_hauptsache_darf_in_die_mitte_alles_andere_geht_an_den_rand():
    s = tw.Sicht.von(A, [GANZ], dicht(VOLL))
    r, wie, _ = lege(s, sinn="haupt", art="gross")
    assert wie == "mitte" and abs((r[0] + r[2]) / 2 - 960) < 4
    for formen in ((LISTE,), (NETZ,)):
        for sinn in ("", "nebenbei"):
            r, wie, t = lege(s, formen, sinn)
            assert wie in ("leicht", "rand") and (r[0] > 1300 or r[2] < 620) and t["gross"] >= 0.6, (r, wie)
    ueberall = tw.Sicht.von(A, [GANZ], dicht((0, 0, 1920, 1080)))
    klein, gross = lege(ueberall)[0], lege(ueberall, sinn="haupt")[0]
    assert (klein[2] - klein[0]) * (klein[3] - klein[1]) < 0.76 * (gross[2] - gross[0]) * (gross[3] - gross[1])


def test_was_dazu_gehoert_steht_neben_seiner_stelle_und_deckt_sie_nie_zu():
    for flaeche, stelle in (((60, 60, 760, 1000), (100, 300, 500, 360)), (VOLL, (320, 480, 1500, 540)), ((1200, 60, 1860, 1000), (1220, 700, 1700, 760))):
        bei = bild(stelle)
        r, _, t = lege(tw.Sicht.von(A, [GANZ], dicht(flaeche)), sinn="daneben", bei=bei)
        assert not trifft(r, stelle) and t["gross"] >= 0.6
        weit = max(r[0] - stelle[2], stelle[0] - r[2], r[1] - stelle[3], stelle[1] - r[3])
        assert weit < 420, (stelle, r)


def test_nie_ueber_ein_laufendes_video_und_nie_dort_wo_er_schreibt():
    film = fenster(0, 0, 1920, 1040, "Konzert, YouTube", "chrome.exe")
    for sinn in ("haupt", ""):
        r, _, _ = lege(tw.Sicht.von(A, [film], dicht((0, 60, 1900, 1000)), video=True), sinn=sinn)
        assert not trifft(r, (0, 0, 0.72 * 1920, 0.8 * 1040))
        assert trifft(lege(tw.Sicht.von(A, [film], dicht((0, 60, 1900, 1000)), video=False), sinn="haupt")[0], (0, 0, 0.72 * 1920, 0.8 * 1040))  # es steht still
    schreibt = (820, 500, 822, 524)
    for sinn in ("haupt", "", "daneben"):
        assert not trifft(lege(tw.Sicht.von(A, [GANZ], dicht(VOLL), schreibt=schreibt), sinn=sinn)[0], (700, 500, 960, 540))


GRAPH = {"form": "graph", "kurven": [{"ausdruck": "x^2", "von": 0, "bis": 5}], "marken": [{"x": 2, "y": 4, "text": "4 m"}, {"x": 5, "y": 25, "text": "25 m"}]}
KREISLAUF = {"form": "netz", "text": "Wärmepumpe", "knoten": [{"id": "v", "text": "Verdampfer: nimmt Wärme auf"}, {"id": "k", "text": "Kompressor: presst Gas, braucht Strom"}, {"id": "f", "text": "Verflüssiger: heizt das Haus"}, {"id": "e", "text": "Expansionsventil: senkt den Druck"}],
             "kanten": [{"von": a, "nach": b, "text": t} for a, b, t in (("v", "k", "Gas, kalt"), ("k", "f", "Gas, heiss"), ("f", "e", "flüssig, warm"), ("e", "v", "flüssig, sehr kalt"))]}
TABELLE = {"form": "tabelle", "zeilen": [["Weg", "Dauer", "Preis im Monat", "Gut für"], ["Velo", "25 Minuten", "0 Franken", "Kondition und Laune"], ["Auto", "22 Minuten bei wenig Verkehr", "240 Franken mit Parkplatz", "Grosse Einkäufe"]]}
MODELL = {"form": "modell", "text": "Haus", "teile": [{"art": "quader", "text": "Haus", "punkte": [[-20, 0, -15], [20, 25, 15]]}, {"art": "zylinder", "text": "Turm", "punkte": [[25, 0, 0], [25, 40, 0]], "r": 5}]}


@pytest.mark.parametrize("formen", [(KREISLAUF,), (GRAPH, LISTE), (TABELLE,), (KREISLAUF, {"form": "anteile", "text": "Woher die Heizwärme kommt", "werte": [{"name": "Umwelt", "wert": 70}, {"name": "Strom", "wert": 30}]}), (NETZ, TABELLE, LISTE), (MODELL, LISTE)], ids=lambda f: "+".join(q["form"] for q in f))
def test_neben_video_karte_und_schreibstelle_ist_sie_schmal_und_trotzdem_lesbar(formen):
    """Ein grosser Inhalt, und frei ist nur ein Streifen: Sie ordnet sich um und schreibt nicht kleiner, als man lesen kann. Darüber geht sie nie."""
    from dirigent.einteilung import Einteilung
    from dirigent.platz import MASS, nutzhoehe
    film, karte = fenster(0, 0, 1920, 1040, "Konzert, YouTube", "chrome.exe"), [B * 0.68, H * 0.55, B, H]
    lagen = ((tw.Sicht.von(A, [film], dicht((0, 60, 1900, 1000)), video=True), (0, 0, 0.72 * 1920, 0.82 * 1040)), (tw.Sicht.von(A, [GANZ], dicht((0, 0, 1920, 1080)), karte=karte), [v * 1920 / B for v in karte]),
             (tw.Sicht.von(A, [GANZ], dicht(VOLL), schreibt=(820, 500, 822, 524)), (700, 500, 960, 540)))
    mass = nutzhoehe(H, 74) / MASS
    for sicht, tabu in lagen:
        for sinn, art in (("", ""), ("haupt", ""), ("haupt", "gross")):
            r, wie, t = lege(sicht, formen, sinn, art)
            assert not trifft(r, tabu), (r, wie)
            e = Einteilung([bereite(dict(f)) for f in formen], T["text"])
            b, h = (t["x2"] - t["x"]) / mass, (t["y2"] - t["y"]) / mass
            assert e.lesbar(*e.bester(b, h), b, h) >= 0.99, (b, h, wie)


def test_zwei_fenster_sie_deckt_das_zu_an_dem_er_nicht_arbeitet():
    for vorn, hinten in ((LINKS, RECHTS), (RECHTS, LINKS)):
        s = tw.Sicht.von(A, [vorn, hinten], dicht((40, 60, 920, 1000), (1000, 60, 1880, 1000)))
        for sinn in ("", "haupt"):
            assert not trifft(lege(s, sinn=sinn)[0], (vorn.links + 40, 60, vorn.rechts - 40, 1000))


def test_sie_steht_nicht_mit_einem_streifen_ueber_dem_rand_eines_fensters():
    r, _, _ = lege(tw.Sicht.von(A, [LINKS], dicht((40, 60, 800, 1000))))
    assert r[0] >= 959


def test_zufaellige_bildschirme_nie_ueber_verbotenem_immer_auf_dem_schirm_und_schnell():
    rng, dauer = np.random.default_rng(5), []
    for _ in range(60):
        fe = []
        for _ in range(rng.integers(0, 4)):
            l, o = rng.integers(0, 1200), rng.integers(0, 500)
            fe.append(fenster(int(l), int(o), int(l + rng.integers(300, 1900 - l + 1 if l < 1500 else 400)), int(o + rng.integers(200, 1040 - o))))
        d = dicht(*[(int(x), int(y), int(x + 500), int(y + 300)) for x, y in zip(rng.integers(0, 1400, 3), rng.integers(0, 700, 3))])
        schreibt = (int(rng.integers(200, 1700)), int(rng.integers(100, 900)))
        s = tw.Sicht.von(A, fe, d, maus=schreibt, schreibt=(*schreibt, schreibt[0] + 2, schreibt[1] + 20))
        sinn = str(rng.choice(["", *tw.SINNE]))
        t0 = time.perf_counter()
        r, wie, t = lege(s, sinn=sinn)
        dauer.append(time.perf_counter() - t0)
        assert r[0] >= 17 and r[1] >= 17 and r[2] <= 1920 - 17 and r[3] <= 1080 - 70, (r, wie)
        assert not trifft(r, (schreibt[0] - 60, schreibt[1], schreibt[0] + 60, schreibt[1] + 20)) and t["gross"] >= 0.55, (sinn, r, wie)
    t0 = time.perf_counter()
    for _ in range(20):
        ordne([dict(T), bereite(dict(NETZ))], B, H, fuss=74)
    ohne = (time.perf_counter() - t0) / 20
    assert np.median(dauer) - ohne < 0.05


# -- Mit den echten Werkzeugen ------------------------------------------------------------------------------------------------------------------
class Augen(at.Augen):
    blick = None

    def alle(self): return list(self.schirme)
    def schirm(self): return self.schirme[self.nr]

    def bild(self, nr=None):
        return b"\xff\xd8bild", Abbild.von(*self.schirme[self.nr if nr is None else nr], max_tokens=1600)


def werk(fe, flaeche=VOLL, schirme=ZWEI[:1]):
    w = bau()
    w.augen = Augen(schirme)
    w.haende.offen, w.haende.maus = fe, (300, 950)
    w.haende.monitore_liste = [{"bereich": (l, o, l + b, o + h), "arbeit": (l, o, l + b, o + h - 40)} for l, o, b, h in schirme]
    w.zeilen = []
    w.protokoll = N(schreibe=lambda art, **f: w.zeilen.append((art, f)))
    w.neues_bild()
    w.buehne_auf(w._abbild)
    w.augen.blick = tw.Blick(w._abbild, fe, dicht(flaeche) if flaeche else dicht())
    return w


def zeichne(w, *formen, **mehr):
    w.runde([at.ruf("zeichne", formen=[T, *formen], **mehr)])
    t = [f for _, _, f in w.zeichnungen if f["form"] == "tafel"][-1]
    a = w._abbild_von(t["schirm"])
    return [*a.zum_schirm(t["x"], t["y"]), *a.zum_schirm(t["x2"], t["y2"])], t


def test_kein_platz_hier_und_dort_ist_nichts_dann_auf_dem_anderen_bildschirm():
    w = werk([GANZ], schirme=ZWEI)
    r, t = zeichne(w, NETZ)
    assert t["schirm"] == (1920, 0) and abs((r[0] + r[2]) / 2 - 2880) < 4
    assert [p for p in w.buehne.post if p["art"] == "schirm"][-1]["links"] == 1920  # die Bühne kommt mit
    assert not [z for z in w.zeilen if z[0] == "fehler"] and [z[1]["wie"] for z in w.zeilen if z[0] == "tafel_ort"] == ["frei"]
    r2, t2 = zeichne(w, {**LISTE, "text": "Noch etwas"})  # was dazukommt, kommt dorthin, wo sie steht
    assert t2["schirm"] == (1920, 0)


@pytest.mark.parametrize("warum, stellt", [
    ("gehört hierher", dict(sinn="daneben", bei=[300, 300, 700, 340])), ("ist die Hauptsache", dict(sinn="haupt")), ("dort läuft ein Video", dict(film=True)), ("dort ist die Maus", dict(maus=(2500, 500))),
    ("er sagte, wohin", dict(wo="links")), ("hier ist Platz", dict(flaeche=(60, 60, 700, 1000)))])
def test_sonst_bleibt_sie_auf_seinem_bildschirm(warum, stellt):
    dort = [fenster(1920, 0, 3840, 1080, "Konzert, YouTube", "chrome.exe")] if stellt.pop("film", False) else []
    maus = stellt.pop("maus", None)
    w = werk([GANZ, *dort], stellt.pop("flaeche", VOLL), ZWEI)
    w.haende.maus = maus or w.haende.maus
    w.video_laeuft = lambda: bool(dort)
    r, t = zeichne(w, NETZ, **stellt)
    assert t["schirm"] == (0, 0), warum
    if "bei" in stellt:
        assert not trifft([t[k] for k in ("x", "y", "x2", "y2")], stellt["bei"])


def test_was_er_sagt_geht_vor_und_gilt_auch_fuer_die_naechste():
    w = werk([GANZ], schirme=ZWEI)
    assert w.tafel_umziehen("unten links") is False
    r, t = zeichne(w, LISTE)
    assert t["schirm"] == (0, 0) and r[0] < 30 and r[3] > 850


def zieh(w, r, t, x, y):
    b, h = r[2] - r[0], r[3] - r[1]
    assert w.tafel_gelegt(t["nr"], [x, y, x + b, y + h])
    return x + b / 2, y + h / 2


def test_gezogen_gilt_nur_fuer_diese_die_naechste_sucht_sich_wieder_selbst_den_ort():
    """Die verschobene bleibt, "ausser man sagt, ja, bleib da, aber das wird sehr selten passieren"."""
    w = werk([GANZ])
    r, t = zeichne(w, NETZ, sinn="daneben")
    zieh(w, r, t, 500, 40)
    r2, _ = zeichne(w, {**NETZ, "text": "Neu"}, sinn="daneben", vorher_wischen=True)
    assert r2 == r  # wieder dort, wo er sie selbst hinstellte
    dort = werk([GANZ], schirme=ZWEI)
    r, t = zeichne(dort, LISTE, sinn="daneben")
    zieh(dort, r, t, 500, 40)
    dort._neues_thema()
    dort.wische_alles()
    assert zeichne(dort, NETZ)[1]["schirm"] == (1920, 0)  # und die nächste darf auch wieder hinüber


def test_was_auf_die_gezogene_noch_dazukommt_bleibt_bei_ihr_auch_wenn_sie_waechst():
    w = werk([GANZ], (40, 60, 420, 1000))
    r, t = zeichne(w, LISTE)
    x, y = zieh(w, r, t, 700, 300)
    for i in range(3):
        r2, t2 = zeichne(w, {**LISTE, "text": f"Teil {i}", "name": f"n{i}"})
        assert t2["nr"] == t["nr"] and sum(f["form"] == "tafel" for _, _, f in w.zeichnungen) == 1
        assert abs((r2[0] + r2[2]) / 2 - x) < 40 and abs((r2[1] + r2[3]) / 2 - y) < 120, (i, r2)
    assert r2[2] - r2[0] > r[2] - r[0]  # sie wuchs, um dieselbe Mitte
    assert w._weiche_aus() is False  # und von selbst geht sie dort nicht mehr weg


def test_beim_umblaettern_steht_die_naechste_seite_wo_er_die_letzte_hinzog(monkeypatch):
    monkeypatch.setattr("dirigent.werkzeuge.time.sleep", lambda s: None)
    w = werk([LINKS], (40, 60, 920, 1000))
    viel = {"form": "tabelle", "zeilen": [["Name", "Wert", "Bemerkung"]] + [[f"Zeile {i}", str(i), "etwas Längeres dazu"] for i in range(9)]}
    echt, gezogen = w._sprich_einmal if hasattr(w, "_sprich_einmal") else None, []

    def sprich(*a, **k):
        if not gezogen and (tafeln := w._tafeln()):
            t = tafeln[-1]
            a_ = w.abbild
            q = [*a_.zum_schirm(t["x"], t["y"]), *a_.zum_schirm(t["x2"], t["y2"])]
            gezogen.append([q[0] - 300, q[1], q[2] - 300, q[3]])
            w.tafel_gelegt(t["nr"], gezogen[0])
        return echt(*a, **k)
    monkeypatch.setattr(w, "_sprich_einmal", sprich)
    w.runde([at.ruf("erklaere", titel="Thema", schritte=[{"satz": f"Satz {i}.", "formen": [{**viel, "name": f"n{i}"}]} for i in range(3)], frage="Klar?")])
    t = w._tafeln()[-1] if w._ort is not None else [f for _, _, f in w.zeichnungen if f["form"] == "tafel"][-1]
    assert gezogen and abs(w._abbild.zum_schirm(t["x"], 0)[0] - gezogen[0][0]) < 12


def test_bleib_da_gilt_fuer_alle_bis_er_es_aufhebt():
    w = werk([GANZ], schirme=ZWEI)
    r, t = zeichne(w, LISTE, sinn="daneben")
    x, _ = zieh(w, r, t, 500, 40)
    aus = w.runde([at.ruf("tafel", immer=True)])[0]
    assert not aus.get("is_error") and "auch dorthin" in str(aus["content"])
    w.wische_alles()
    r2, t2 = zeichne(w, {**NETZ, "text": "Neu"})
    assert t2["schirm"] == (0, 0) and abs((r2[0] + r2[2]) / 2 - x) < 40
    w.runde([at.ruf("tafel", immer=False)])
    w.wische_alles()
    assert zeichne(w, {**NETZ, "text": "Nochmals"})[1]["schirm"] == (1920, 0)
    w.wische_alles()
    assert w.runde([at.ruf("tafel", immer=True)])[0].get("is_error")  # es steht keine da


def test_im_videomodus_bei_einer_praesentation_und_ohne_wissen_gilt_der_feste_platz():
    fest = werk([], None)
    fest.augen.blick = None
    soll = zeichne(fest, NETZ)[0]
    w = werk([GANZ], schirme=ZWEI)
    w.wie_immer = lambda: True
    r, t = zeichne(w, NETZ)
    assert r == soll and t["schirm"] == (0, 0)
    kaputt = werk([GANZ], schirme=ZWEI)
    kaputt.video_laeuft = lambda: 1 / 0
    assert zeichne(kaputt, NETZ)[0] == soll and [z for z in kaputt.zeilen if z[0] == "fehler"]


def test_die_naechste_kommt_an_denselben_ort():
    w = werk([LINKS], (40, 60, 920, 1000))
    r, _ = zeichne(w, NETZ)
    w.haende.offen = [fenster(0, 0, 900, 1040)]  # inzwischen etwas schmaler gezogen
    w.augen.blick = tw.Blick(w._abbild, w.haende.offen, dicht((40, 60, 860, 1000)))
    assert zeichne(w, {**NETZ, "text": "Weiter"}, vorher_wischen=True)[0] == r


def test_eine_erklaerung_steht_auf_allen_seiten_gleich_und_waechst_nicht_ueber_seinen_text(monkeypatch):
    monkeypatch.setattr("dirigent.werkzeuge.time.sleep", lambda s: None)
    w = werk([LINKS], (40, 60, 920, 1000))
    schritte = [{"satz": f"Satz {i}.", "formen": [{**LISTE, "name": f"n{i}", "text": f"Teil {i}"}]} for i in range(5)]
    w.runde([at.ruf("erklaere", titel="Thema", schritte=schritte, frage="Klar?")])
    tafeln = [f for p in w.buehne.post if p["art"] == "zeichne" for f in p["formen"] if f["form"] == "tafel"]
    assert tafeln and len({(f["x"], f["y"], f["x2"], f["y2"]) for f in tafeln}) == 1 and tafeln[0]["x"] >= 958


# -- Steht sie einmal ---------------------------------------------------------------------------------------------------------------------------
def schreibend(w):
    tasten = N(tasten=0)
    w.haende.welt = N(eingaben=lambda: N(tasten=tasten.tasten))
    w.haende.schreibstelle = lambda: w.haende.stelle
    w.haende.stelle = None

    def schau(mal=6):
        aus = []
        for _ in range(mal):
            w._geschaut = -1e9
            aus.append(w.tafel_im_weg())
            if (f := w.__dict__.get("_schreib_faden")) is not None:
                f.join(2)
        return aus
    return tasten, schau


def test_schreibt_er_darunter_gleitet_sie_einmal_weg_sonst_bleibt_sie(monkeypatch):
    w = werk([GANZ], (300, 100, 1000, 1000))
    r, t = zeichne(w, NETZ, sinn="haupt")
    tasten, schau = schreibend(w)
    mitte = int((r[0] + r[2]) / 2), int((r[1] + r[3]) / 2)
    w.haende.stelle = (*mitte, mitte[0] + 2, mitte[1] + 20)
    w.haende.offen = [fenster(100, 100, 700, 600, "Neu")]  # ein anderes Fenster geht darunter auf: Sie bleibt
    assert not any(schau())
    tasten.tasten = 3
    w.buehne.post.clear()
    assert schau().count(True) == 1
    neu = next(f for _, _, f in w.zeichnungen if f["form"] == "tafel")
    a = w.abbild
    q = [*a.zum_schirm(neu["x"], neu["y"]), *a.zum_schirm(neu["x2"], neu["y2"])]
    assert not trifft(q, (mitte[0] - 100, mitte[1], mitte[0] + 100, mitte[1] + 20)) and [p["art"] for p in w.buehne.post] == ["verlege"] and w.buehne.post[0]["eile"]
    w.haende.stelle = ((q[0] + q[2]) // 2, (q[1] + q[3]) // 2, (q[0] + q[2]) // 2 + 2, (q[1] + q[3]) // 2 + 20)  # nun schreibt er dort: Einmal genügt, sie flieht nicht vor ihm
    tasten.tasten = 9
    assert not any(schau())


@pytest.mark.parametrize("warum", ["er zog sie hin", "er sagte es", "daneben", "Videomodus", "Morph tippt selbst"])
def test_dann_bleibt_sie_auch_wenn_er_tippt(warum):
    w = werk([GANZ])
    r, t = zeichne(w, NETZ, sinn="haupt")
    tasten, schau = schreibend(w)
    mitte = int((r[0] + r[2]) / 2), int((r[1] + r[3]) / 2)
    w.haende.stelle = (*mitte, mitte[0] + 2, mitte[1] + 20) if warum != "daneben" else (60, 1000, 62, 1020)
    if warum == "er zog sie hin":
        w.tafel_gelegt(t["nr"], [r[0] + 60, r[1], r[2] + 60, r[3]])
    elif warum == "er sagte es":
        w.tafel_wo = "mitte"
    elif warum == "Videomodus":
        w.wie_immer = lambda: True
    elif warum == "Morph tippt selbst":
        w._fuehrt = True
    schau(1)
    tasten.tasten = 5
    assert not any(schau()) and not [z for z in w.zeilen if z[0] == "fehler"]


def test_claude_kennt_sinn_und_bei_und_sie_stehen_vor_den_formen():
    for name, danach in (("zeichne", "formen"), ("erklaere", "schritte")):
        felder = list(EIGENE_NAMEN[name]["properties"])
        assert felder.index("sinn") < felder.index(danach) and felder.index("bei") < felder.index(danach)
    w = werk([GANZ])
    for angaben, soll in (({"sinn": "haupt"}, ("haupt", None)), ({"bei": [5, 6, 1, 2]}, ("daneben", [1, 2, 5, 6])), ({"sinn": "quer", "bei": [1, 2, 3]}, ("", None)), (None, ("", None)), ({"bei": [1, 2, 3, True]}, ("", None))):
        w.sinn_merken(angaben)
        assert w._sinn == soll


@pytest.mark.parametrize("sinn, schirm", [("", (1920, 0)), ("haupt", (0, 0))])
def test_auch_was_er_schon_beim_schreiben_zeichnet_sucht_sich_den_platz_und_bleibt_dort(sinn, schirm):
    from dirigent.mitzeichnen import Eingabe
    w = werk([GANZ], schirme=ZWEI)
    e = Eingabe("zeichne", "k", time.monotonic)
    e.strom.lies(f'{{"sinn": "{sinn}", "formen": [' if sinn else '{"formen": [')
    seit = time.perf_counter()
    assert w.vorgezogen_beginn(e, [T, LISTE])
    dauer = time.perf_counter() - seit
    t = next(f for _, _, f in w.zeichnungen if f["form"] == "tafel")
    assert t["schirm"] == schirm and dauer < 0.4
    w._vorgezogen = e
    text, _ = w._w_zeichne([T, LISTE, {**NETZ, "name": "n"}], **({"sinn": sinn} if sinn else {}))
    da = [f for _, _, f in w.zeichnungen]
    assert text.startswith("OK") and {f["schirm"] for f in da} == {schirm} and sum(f["form"] == "tafel" for f in da) == 1 and len(da) == 3


def test_passt_es_klein_nicht_mehr_lesbar_nimmt_er_lieber_ihre_groesse_als_einen_fehler():
    voll = [{"form": "tabelle", "zeilen": [["Name", "Wert", "Bemerkung", "Quelle"]] + [[f"Zeile {i}", str(i), "etwas Längeres dazu", "Skript"] for i in range(9)]}, {**NETZ, "name": "n"}, {**LISTE, "name": "l"}]
    fest = werk([], None)
    fest.augen.blick = None
    assert zeichne(fest, *voll)[1]
    for sinn in ("", "daneben", "nebenbei"):
        w = werk([GANZ], (0, 0, 1920, 1080))
        r, t = zeichne(w, *voll, **({"sinn": sinn} if sinn else {}))
        assert t["gross"] >= 0.5 and r[2] <= 1920 and r[3] <= 1080 and not [z for z in w.zeilen if z[0] == "fehler"]


def test_wo_er_schreibt_fragt_er_im_hintergrund_und_haelt_nie_auf():
    w = werk([GANZ])
    w.haende.schreibstelle = lambda: time.sleep(0.4) or (700, 500, 702, 520)
    t0 = time.perf_counter()
    w.neues_bild()
    assert time.perf_counter() - t0 < 0.2 and w._schreibt is None
    w._schreib_faden.join(2)
    assert w._schreibt[0] == (700, 500, 702, 520)
    r, _ = zeichne(w, NETZ, sinn="haupt")
    assert not trifft(r, (640, 500, 760, 520))


def test_waechst_sie_dann_nicht_ueber_seinen_text():
    for flaeche, waechst in (((40, 60, 920, 1000), False), ((40, 60, 420, 1000), True)):
        w = werk([GANZ], flaeche)
        zeichne(w, NETZ, sinn="nebenbei")
        with w._auf(w._abbild), w._tafel_sperre:
            t = w._tafeln()[-1]
            t = w._setze_tafel(t, w._neben(t, [0, 0, 1, 1]), merken=False) or w._tafeln()[-1]
            w.zeichnungen = [(s, d, {**f, "groesse": "mittel"} if f["form"] == "tafel" else f) for s, d, f in w.zeichnungen]
            t = w._tafeln()[-1]
            assert w._mehr_platz(t) is waechst, flaeche
            neu = w._tafeln()[-1]
        assert not trifft([neu[k] * 1920 / B for k in ("x", "y", "x2", "y2")], flaeche)


def test_eine_unsichtbare_ueberlagerung_ist_nicht_das_vordere_fenster():
    ueber = fenster(0, 0, 1920, 1080, "NVIDIA GeForce Overlay", "nvidia overlay.exe")
    w = werk([ueber, LINKS, RECHTS], None)
    w.augen.blick = tw.Blick(w._abbild, w.haende.offen, dicht((40, 60, 920, 1000), (1000, 60, 1880, 1000)))
    w.haende.vorderstes = lambda: (LINKS.hwnd, 0, 0, 960, 1040)
    r, _ = zeichne(w, NETZ)
    assert r[0] >= 950


def test_die_figur_bekommt_dieselbe_karte_nur_wenn_er_sie_kennt_und_nur_einmal():
    w = werk([LINKS, RECHTS], (40, 60, 920, 1000))
    karten = lambda: [p for p in w.buehne.post if p["art"] == "inhalt"]  # noqa: E731
    zeichne(w, NETZ)
    zeichne(w, {**LISTE, "text": "Mehr"})
    [k] = karten()  # nichts änderte sich: einmal genügt
    zeilen = [k["voll"][i:i + k["spalten"]] for i in range(0, len(k["voll"]), k["spalten"])]
    assert (len(zeilen), k["spalten"]) == (-(-H // 16), -(-B // 16)) and k["feld"][0] * k["spalten"] >= 1920 and k["feld"][1] * len(zeilen) >= 1080
    assert zeilen[20][20] == "9" and zeilen[20][60] == "0"  # Text im vorderen Fenster; im anderen steht nichts
    w.wie_immer = lambda: True  # Videomodus: Sie steht wieder, wo sie immer stand
    zeichne(w, {**LISTE, "text": "Noch mehr"})
    assert karten()[-1] == {"art": "inhalt", "spalten": 0}
    dort = werk([GANZ], schirme=ZWEI)
    zeichne(dort, NETZ)
    assert not [p for p in dort.buehne.post if p["art"] == "inhalt"]  # auf dem anderen Bildschirm kennt er nur die Fenster
    ohne = werk([], None)
    ohne.augen.blick = None
    zeichne(ohne, NETZ)
    assert not [p for p in ohne.buehne.post if p["art"] == "inhalt"]
