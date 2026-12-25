"""Geführter Modus (fuehrung.py): Morph zeigt, der Nutzer klickt. Zeit und Windows sind Attrappen."""
import threading
from types import SimpleNamespace as N

import pytest

import attrappen as at
from dirigent import fuehrung, konfig, mcp_dienst, schwarm
from dirigent.fuehrung import Angehalten, Fuehrung, fuehrwort, soll_selbst
from dirigent.haften import Marken, Stand
from dirigent.hirn import SYSTEM
from dirigent.protokoll import Protokoll
from dirigent.werkzeuge import BEIM_FUEHREN, EIGENE_NAMEN, NUR_DIRIGENT, Werkzeuge
from test_figur import dirigent
from test_kern import hirn
from test_marken import KREIS, Uhr, Welt


class Mund(at.Mund):
    def __init__(self):
        super().__init__()
        self.spricht, self.gestillt = threading.Event(), 0
    def still(self):
        self.gestillt += 1
        self.spricht.clear()


def bau(plan=(), mit_welt=True):
    """plan: [(Sekunde, Tat)], die Tat bekommt (Fuehrung, Welt)."""
    post, uhr, welt, stopp, plan = [], Uhr(), Welt(), threading.Event(), sorted(plan, key=lambda p: p[0])
    m = Marken(post.append, welt if mit_welt else None, uhr=uhr, faden=False)
    start = uhr.t

    def schlafe(s):
        uhr.t += s
        while plan and uhr.t - start >= plan[0][0]:
            plan.pop(0)[1](f, welt)
        m.blick()
    f = Fuehrung(m, post.append, Mund(), stopp, uhr, schlafe)
    f.post, f.welt, f.uhr0 = post, welt, uhr
    return f


def klick(x, y): return lambda f, w: w.tu(klicks=1, klick_ort=(x, y))
def vorn(titel): return lambda f, w: w.f.update({w.oben[0]: Stand(w.f[w.oben[0]].rahmen, titel)})
def tippe(**mehr): return lambda f, w: w.tu(tasten=1, **mehr)


def test_wartet_bis_auf_die_stelle_geklickt_ist():
    f = bau([(5.0, klick(350, 220))])
    satz = f.schritt("Oben auf Export.", KREIS)
    assert satz.startswith("Der Nutzer hat auf die markierte Stelle geklickt.") and 5.0 < f.uhr0.t - 100 < 6.2
    arten = [p["art"] for p in f.post]
    assert arten[:3] == ["marken", "fuehrung", "sage"] and "getroffen" in arten and f.post[2]["haelt"] is True
    assert f.mund.gesagt == ["Oben auf Export."] and f.an and not f.wartet


def test_die_naechste_marke_gleitet_von_der_letzten():
    f = bau([(1, klick(350, 220)), (4, klick(520, 420))])
    f.schritt("Eins.", KREIS)
    f.schritt("Zwei.", {**KREIS, "x": 500, "y": 400, "x2": 540, "y2": 440})
    setze = [p["setze"][0] for p in f.post if p["art"] == "marken"]
    assert setze[1]["aus"] == setze[0]["id"]


def test_klick_daneben_kein_wort_erst_in_ruhe_dann_neu_hinsehen():
    f = bau([(1, klick(800, 600))])
    satz = f.schritt("Hier.", KREIS)
    assert "woanders" in satz and "Erwähnen Sie es nicht" in satz and f.uhr0.t - 101 >= fuehrung.DANEBEN_S
    assert f.mund.gesagt == ["Hier."] and "getroffen" not in [p["art"] for p in f.post]


def test_wer_oft_daneben_klickt_wird_nicht_staendig_unterbrochen():
    f = bau([(n, klick(800, 600)) for n in range(1, 60, 4)] + [(70, klick(350, 220))])
    antworten = []
    while not antworten or "markierte Stelle geklickt" not in antworten[-1]:
        antworten.append(f.schritt("" if antworten else "Hier.", KREIS))
    assert len(antworten) <= 5 and f.mund.gesagt == ["Hier."]


def test_getroffen_auch_wenn_das_fenster_gewandert_ist():
    f = bau([(1, lambda f, w: w.schieb(300, 200)), (2, klick(650, 420))])
    assert "markierte Stelle" in f.schritt("Hier.", KREIS)


def test_tippen_bis_es_still_wird_oder_enter():
    f = bau([(1, klick(350, 220)), (2, tippe()), (3, tippe()), (4, tippe())])
    assert "getippt" in f.schritt("Ihren Namen.", KREIS, "tippen") and 6.4 < f.uhr0.t - 100 < 7.5
    f = bau([(2, tippe(abschluss=1))])
    f.schritt("Ihren Namen.", KREIS, "tippen")
    assert f.uhr0.t - 100 < 3


def test_auf_ein_fenster_warten():
    f = bau([(2, vorn("Drucken"))])
    satz = f.schritt("Drücken Sie Strg und P.", None, "aenderung", "Drucken")
    assert "wohl das Erwartete" in satz and f.uhr0.t - 100 < 3


def test_anderer_weg_ist_in_ordnung():
    f = bau([(2, vorn("Drucken"))])
    assert "einen anderen Weg gegangen" in f.schritt("Hier.", KREIS)


@pytest.mark.parametrize("wort, erwartet", [("Weiter", "Schritt erledigt"), ("Zurück", "einen Schritt zurück"), ("Wo ist denn der Knopf?", "Wo ist denn der Knopf?"), ("das reicht", "beendet")])
def test_gesagt(wort, erwartet):
    f = bau([(1, lambda f, w: f.hoert(wort, True))])
    satz = f.schritt("Hier.", KREIS)
    assert erwartet in satz and f.an is (wort != "das reicht")


def test_nochmal_ohne_claude():
    f = bau([(1, lambda f, w: f.hoert("Nochmal", False)), (3, klick(350, 220))])
    assert "markierte Stelle" in f.schritt("Oben auf Export.", KREIS)
    assert f.mund.gesagt == ["Oben auf Export."] * 2 and {"art": "fuehrung", "marke": "m1", "puls": True} in f.post


def test_eine_frage_waehrend_claude_ueberlegt_geht_vor():
    f = bau([(1, klick(350, 220))])
    f.schritt("Eins.", KREIS)
    assert f.hoert("Was war das eben?", True) and f.hoert("weiter", True)
    n = len(f.post)
    assert "Was war das eben?" in f.schritt("Zwei.", KREIS) and len(f.post) == n and "Zwei." not in f.mund.gesagt


def test_notstopp_sofort_und_nichts_bleibt():
    f = bau([(1, lambda f, w: f.stopp.set())])
    with pytest.raises(Angehalten):
        f.schritt("Hier.", KREIS)
    assert f.uhr0.t - 100 < 1.2 and not f.wartet


def test_nach_vier_minuten_ist_schluss():
    f = bau()
    satz = f.schritt("Hier.", KREIS)
    assert "Seit vier Minuten" in satz and not f.an and f.post[-1]["art"] == "marken_weg"
    assert sum(p.get("puls", False) for p in f.post) == 1 and f.mund.gesagt == ["Hier."]  # einmal atmen, kein Nachfragen


def test_marke_verschwunden_dann_neu_hinsehen():
    f = bau([(1, lambda f, w: (w.tu(rad=1, rad_ort=(500, 500))))])  # gerollt, und kein Element, an dem sie haften könnte
    assert "nicht mehr zu sehen" in f.schritt("Hier.", KREIS)
    f = bau([(1, lambda f, w: w.f.pop(1))])  # Fenster zu: Der Bildschirm ist ein anderer
    assert "geändert" in f.schritt("Hier.", KREIS)


def test_ohne_windows_wartet_er_auf_worte():
    f = bau([(2, lambda f, w: f.hoert("weiter", True))], mit_welt=False)
    assert "erledigt" in f.schritt("Hier.", KREIS)


def test_wer_schon_klickt_muss_den_satz_nicht_zu_ende_hoeren():
    f = bau([(0.1, lambda f, w: f.mund.spricht.set()), (1, klick(350, 220))])
    f.schritt("Ein langer Satz.", KREIS)
    assert f.mund.gestillt == 1


def test_fertig_mit_kleinem_haken():
    f = bau([(1, klick(350, 220))])
    f.schritt("Eins.", KREIS)
    f.fertig()
    assert f.post[-1] == {"art": "haken", "id": "m1"} and not f.an and not f.marken._marken and not f.hoert("weiter", True)


# -- Worte ------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, wort", [("weiter", "weiter"), ("Okay, weiter bitte.", "weiter"), ("Next step, please", "weiter"), ("Hab ich", "weiter"), ("Geh zurück", "zurück"), ("Wo genau?", "nochmal"),
                                       ("Say that again", "nochmal"), ("Das reicht, danke", "schluss"), ("Weiter unten steht noch etwas", ""), ("Geh zurück zur letzten Folie", ""), ("Wo ist der Knopf", ""), ("Mach du das", "")])
def test_fuehrworte(satz, wort):
    assert fuehrwort(satz) == wort


@pytest.mark.parametrize("satz, ja", [("Mach du das bitte", True), ("Ich kann das nicht, mach du das.", True), ("Klick du drauf", True), ("Kannst du das für mich ausfüllen?", True), ("Übernimm das", True),
                                      ("Can you do it for me?", True), ("Do it yourself, please", True), ("Mach du das nicht", False), ("Wie machst du das?", False), ("Muss ich das selbst machen?", False),
                                      ("Kannst du das nochmals machen?", False), ("Schreib, was du siehst", False), ("Don't do it for me", False), ("What do you do here?", False), ("Ja", False),
                                      ("Du darfst nichts anklicken", False), ("Geht das auch, ohne dass du das machst?", False), ("You just take a look", False), ("Da steht Übernimm", False), ("Take over, please", True)])
def test_nur_ein_deutlicher_satz_gibt_das_handeln_ab(satz, ja):
    assert soll_selbst(satz) is ja


def test_ohne_taste_nur_das_eindeutige():
    assert fuehrwort("weiter", True) == "weiter" and fuehrwort("wo", True) == "" and fuehrwort("das reicht", True) == ""


# -- Werkzeug -----------------------------------------------------------------------------------------------------------------------------------------------
def werk(monkeypatch, antwort="Der Nutzer hat geklickt."):
    w = Werkzeuge(at.Haende(), at.Augen(), at.Buehne(), Mund(), at.Freigabe(ja := True), konfig.lies().regeln, Protokoll(None), at.stoppknopf())
    assert ja
    w.neues_bild()
    gesehen = []
    monkeypatch.setattr(w.fuehrung, "schritt", lambda *a: (gesehen.append(a), setattr(w.fuehrung, "an", True), setattr(w.fuehrung, "nur_zeigen", True), antwort)[-1])
    return w, gesehen


def test_werkzeug_gibt_ergebnis_und_neues_bild(monkeypatch):
    w, gesehen = werk(monkeypatch)
    e = w.runde([at.ruf("fuehre", satz="Hier.", x=100, y=50, x2=160, y2=80)])[0]
    assert "is_error" not in e and e["content"][0]["text"].startswith("Der Nutzer") and e["content"][1]["type"] == "image"
    satz, form, warte, titel = gesehen[0]
    assert (form["x"], form["y"]) == w.abbild.zum_schirm(100, 50) and form["form"] == "kreis" and (satz, warte, titel) == ("Hier.", "klick", "")


def test_morph_klickt_im_gefuehrten_modus_nie_selbst(monkeypatch):
    w, _ = werk(monkeypatch)
    w.runde([at.ruf("fuehre", satz="Hier.", x=100, y=50, x2=160, y2=80)])
    for ruf in (at.ruf("left_click", True, coordinate=[5, 5]), at.ruf("type", True, text="x"), at.ruf("key", True, text="Return"), at.ruf("oeffne", name="paint"), at.ruf("klick_element", nummer=0)):
        assert "macht der Nutzer alles selbst" in w.runde([ruf])[0]["content"]
    w.runde([at.ruf("fuehre", satz="Geschafft.", fertig=True)])  # bis v7 hob Claude die Sperre damit selbst auf
    assert "macht der Nutzer alles selbst" in w.runde([at.ruf("left_click", True, coordinate=[5, 5])])[0]["content"] and not w.haende.taten()
    w.dauer = N(laeuft=True, ergebnisse=[1], weiterer_durchgang=True, schon_nein=lambda *a: "", gesperrt=lambda: None)
    w.neuer_auftrag()  # der nächste Durchgang desselben langen Auftrags
    assert w.runde([at.ruf("left_click", True, coordinate=[5, 5])])[0]["is_error"]
    w.dauer = None
    w.neuer_auftrag()
    assert "is_error" not in w.runde([at.ruf("left_click", True, coordinate=[5, 5])])[0]


def test_nach_einem_satz_an_ihn_entscheidet_claude_und_nur_bis_zum_naechsten_schritt():
    w = Werkzeuge(at.Haende(), at.Augen(), at.Buehne(), Mund(), at.Freigabe(True), konfig.lies().regeln, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    w.fuehrung.an = True
    assert w.fuehrung.hoert("Wo ist denn der Knopf?", True)
    assert "Wo ist denn der Knopf?" in w.runde([at.ruf("fuehre", satz="Hier.", x=100, y=50, x2=160, y2=80)])[0]["content"][0]["text"]
    klick, f = at.ruf("left_click", True, coordinate=[5, 5]), w.fuehrung
    assert f.frei
    w.runde([at.ruf("fuehre", satz="Gut.", fertig=True)])  # er beantwortete sie: Wieder klickt nur der Nutzer
    assert w.runde([klick])[0]["is_error"] and not w.haende.taten()
    f.an = True
    f.hoert("Das ist mir zu kompliziert", True)
    f.schritt("Hier.", None)
    f.hoert("Nein warte, ich hab ihn", True)  # noch ein Satz, bevor Claude handelt: Der geht vor
    assert "ich hab ihn" in w.runde([klick])[0]["content"] and not w.haende.taten() and f.frei
    assert "is_error" not in w.runde([klick])[0] and w.haende.taten() and not f.an and not f.nur_zeigen
    f.an = f.nur_zeigen = f.frei = True
    f.hoert("Das reicht", True)
    assert "möchte aufhören" in w.runde([klick])[0]["content"] and w.runde([klick])[0]["is_error"] and len(w.haende.taten()) == 1


def test_maus_bewegen_ist_im_gefuehrten_modus_kein_stopp(monkeypatch):
    w, _ = werk(monkeypatch)
    monkeypatch.setattr(w.fuehrung, "schritt", lambda *a: (setattr(w.haende, "weg", True), "ok")[-1])  # der Nutzer nimmt die Maus
    e = w.runde([at.ruf("fuehre", satz="Hier."), at.ruf("fuehre", satz="Und hier.")])
    assert not any(x.get("is_error") for x in e)


@pytest.mark.parametrize("eingabe, grund", [(dict(satz=""), "eine Stelle oder einen satz"), (dict(satz="a", x=1, y=1), "es fehlt x2, y2"), (dict(satz="a", form="linie"), "muss eines sein")])
def test_falsche_eingaben(monkeypatch, eingabe, grund):
    w, gesehen = werk(monkeypatch)
    e = w.runde([at.ruf("fuehre", **eingabe)])[0]
    assert e["is_error"] and grund in e["content"] and not gesehen


def test_ein_neuer_auftrag_und_das_ende_beenden_die_fuehrung(monkeypatch):
    for ende in ("neuer_auftrag", "arbeit_weg"):
        w, _ = werk(monkeypatch)
        w.fuehrung.an = True
        getattr(w, ende)()
        assert not w.fuehrung.an


def test_fertig_schliesst_ohne_weitere_runde(tmp_path, monkeypatch):
    w, _ = werk(monkeypatch)
    e = hirn(tmp_path, at.Klient(at.antwort(at.ruf("fuehre", satz="Das war alles.", fertig=True))), w).auftrag("zeig mir, wie das geht")
    assert (e.art, e.text, e.runden) == ("fertig", "Das war alles.", 1)


def test_nur_fuer_den_dirigenten_und_ueber_beide_wege():
    assert "fuehre" in EIGENE_NAMEN and "fuehre" in NUR_DIRIGENT and "fuehre" in {w["name"] for w in mcp_dienst.werkzeugliste()}
    assert "fuehre" not in schwarm.SCHEMAS and "`fuehre`" in SYSTEM and "left_click" not in BEIM_FUEHREN
    assert fuehrung.WARTEN_S < 290  # Claude Code bricht sonst die Verbindung ab


# -- im Hauptprogramm -------------------------------------------------------------------------------------------------------------------------------------------
def haupt(an=True):
    d = dirigent()
    gehoert = []
    d.werkzeuge = N(fuehrung=N(an=an, wartet=True, hoert=lambda t, direkt: (gehoert.append((t, direkt)), direkt or fuehrwort(t, True) != "")[-1]), zeigen_weg=lambda: gehoert.append("weg"), geh_mit=lambda: None)
    d.arbeit = N(is_alive=lambda: True)
    d.noch = []
    d._noch_dran = lambda direkt=True: d.noch.append(direkt)
    return d, gehoert


def test_worte_kommen_zur_fuehrung_statt_noch_dran():
    d, gehoert = haupt()
    d._satz("weiter", False)
    d._satz("Morph, wo finde ich das?", False)
    d._satz("Wo ist der Knopf?", True)
    assert gehoert == [("weiter", False), ("wo finde ich das?", True), ("Wo ist der Knopf?", True)] and d.noch == []
    d._satz("Hast du die Milch gekauft", False)  # nicht an ihn gerichtet
    assert gehoert[-1] == ("Hast du die Milch gekauft", False) and d.noch == []


def test_die_eigene_stimme_fuehrt_nicht():
    d, gehoert = haupt()
    d._satz("weiter", False, eigen=True)
    d.mund.spricht.set()
    d._satz("weiter", False)
    assert gehoert == []


def test_ohne_fuehrung_alles_wie_bisher():
    d, gehoert = haupt(an=False)
    d.alltag._nachholen = lambda: None
    d._satz("Wo ist der Knopf?", True)
    assert gehoert == [] and [v[1] for v in d.alltag.vorgemerkt] == ["Wo ist der Knopf?"]  # kommt nach dem laufenden Auftrag dran


def test_stopp_raeumt_zuerst_auf():
    d, gehoert = haupt()
    d._satz("Stopp", False)
    assert gehoert == ["weg"] and d.stopp.is_set()


def test_figur_ruht_solange_der_nutzer_dran_ist():
    d, _ = haupt()
    d.figur.auftrag = lambda: True
    d.figur.wartet = lambda: d.werkzeuge.fuehrung.wartet or d._ruht()
    assert d.figur.pruefe() == "idle"
    d.werkzeuge.fuehrung.wartet = False
    assert d.figur.pruefe() == "thinking"


def test_figur_je_modus_nur_aenderungen():
    d, _ = haupt()
    d._modus_pruefen()
    assert d.buehne.post == []
    d.ordner, d._leiter = N(an_ist=True), N(_eigene={1: 0, 2: 0, 3: 0})
    d._modus_pruefen()
    d._modus_pruefen()
    assert d.buehne.post == [{"art": "modus", "ordner": True, "schwarm": 3, "ruht": False}]
    d.weg, d.api_bereit = "abo", lambda: False
    d._ende_zeigen("fehler", "Das Abo-Kontingent ist gerade aufgebraucht.")
    d._modus_pruefen()
    assert d.buehne.post[-1]["ruht"] is True
    d._ende_zeigen("fertig", "Erledigt.")
    d._modus_pruefen()
    assert d.buehne.post[-1]["ruht"] is False
