"""Was der Nutzer während der Arbeit sagt, gilt dieser Arbeit; und beim Erklären hat das Steuer, wer mitredet (Rückmeldung zum ersten Test von Version 8)."""
import threading
import time

import pytest

import attrappen as at
from dirigent import werkzeuge
from dirigent.gewohnheiten import zuruf
from dirigent.protokoll import stelle
from dirigent.weiche import farbe_befehl, norm, verstehe
from test_alltag import bau, fertig  # noqa: F401
from test_tafel_aendern import LISTE, MERKE, NETZ, da, feld, gesendet
from test_tor import bau as tor

TURBINE = {"form": "modell", "name": "werk", "text": "Triebwerk", "teile": [{"art": "zylinder", "punkte": [[0, 0, 0], [1, 0, 0]], "r": 1, "text": "Fan"}, {"art": "zylinder", "punkte": [[2, 0, 0], [3, 0, 0]], "r": 1, "text": "Welle"},
                                                                          {"art": "zylinder", "punkte": [[4, 0, 0], [5, 0, 0]], "r": 1, "text": "Turbine"}]}


@pytest.mark.parametrize(("satz", "wie"), [("Schneller!", "eile"), ("Kannst du das bitte schneller machen?", "eile"), ("Das dauert zu lange", "eile"), ("Hurry up", "eile"), ("Spiel das Video schneller ab", ""), ("Wie lange dauert das?", ""),
                                           ("Nein, die andere", "anders"), ("Mach es bitte anders", "anders"), ("Nimm lieber die blaue", "anders"), ("Nicht so, weiter links", "anders"), ("Öffne Spotify", ""),
                                           ("Schreib Tom, dass ich es doch nicht schaffe", ""), ("Such mir ein anderes Lied", "")])
def test_was_ein_zuruf_meint(satz, wie):
    assert zuruf(satz) == wie


def arbeitet(bau):  # noqa: F811
    d = bau()
    d.werkzeuge.zurufe, d.werkzeuge.eilig = d.alltag.zurufe, d.eilig
    ende = threading.Event()
    d.arbeit = threading.Thread(target=ende.wait, args=(8,), daemon=True)
    d.arbeit.start()
    return d, ende


def text(e):
    return e["content"] if isinstance(e["content"], str) else " ".join(b.get("text", "") for b in e["content"])


def test_schneller_gilt_dem_laufenden_auftrag(bau):  # noqa: F811
    d, ende = arbeitet(bau)
    d.satz("Morph, schneller!", False)
    assert d.eilig() and not d.alltag.vorgemerkt and d.mund.gesagt == [] and not d.stopp.is_set()
    e = d.werkzeuge.runde([at.ruf("wische")])[0]
    assert f"[Zuruf {d.werkzeuge.zuruf_code}]" in text(e) and "schneller" in text(e)
    assert "Zuruf" not in text(d.werkzeuge.runde([at.ruf("wische")])[0])  # nur einmal
    ende.set()
    fertig(d)
    assert d.claude.auftraege == []


def test_ein_satz_dazu_kommt_mit_dem_naechsten_ergebnis_und_nicht_nochmals(bau):  # noqa: F811
    d, ende = arbeitet(bau)
    d._auftrag_mit_taste = True
    d.satz("Morph, auf dem linken Bildschirm", False)
    assert d.mund.gesagt == [] and len(d.alltag.vorgemerkt) == 1
    e = d.werkzeuge.runde([at.ruf("wische")])[0]
    assert "«auf dem linken Bildschirm»" in text(e) and d.alltag.vorgemerkt == [] and d._auftrag_mit_taste is False
    ende.set()
    fertig(d)
    assert d.claude.auftraege == []


def test_eine_frage_mitten_hinein_beantwortet_er_sofort_ein_auftrag_dazu_nicht(bau):  # noqa: F811
    from dirigent.satzstrom import Satzstrom
    d, ende = arbeitet(bau)
    d.strom = Satzstrom(lambda s: None)
    d.satz("Morph, wie viele hast du schon geschafft?", True)
    assert "Fragt er etwas, antworten Sie gleich" in text(d.werkzeuge.runde([at.ruf("wische")])[0]) and d.strom._gefragt
    d.strom.beginne()
    d.satz("Morph, nimm auch die vom November", True)
    assert "Fragt er" not in text(d.werkzeuge.runde([at.ruf("wische")])[0]) and not d.strom._gefragt
    ende.set()


def test_kommt_kein_werkzeug_mehr_ist_der_satz_gleich_danach_dran(bau):  # noqa: F811
    d, ende = arbeitet(bau)
    d.satz("Fass die Vorlesung zusammen", True)
    ende.set()
    fertig(d)
    assert d.claude.auftraege == ["Fass die Vorlesung zusammen"]


def test_beim_durchsprechen_und_lernen_kommt_nichts_hinein(bau):  # noqa: F811
    d, ende = arbeitet(bau)
    d.satz("Nimm auch den Ordner Rechnungen", True)
    d.werkzeuge.darf_ablauf = "Rechnung"
    assert d.alltag.zurufe() == [] and len(d.alltag.vorgemerkt) == 1
    ende.set()


def test_nein_mit_weckwort_gilt_dem_laufenden_auftrag_und_beim_lernen_kommt_es_gleich_dran(bau):  # noqa: F811
    """Beendet wird nur mit einem klaren Stopp: Claude hört die Berichtigung, bevor er noch etwas tut (test_maus_pause.py). Wo ihn mitten im Auftrag kein Satz erreicht, beginnt er damit neu."""
    d, ende = arbeitet(bau)
    d.werkzeuge.erstes_werkzeug = "oeffne"  # er hat schon etwas getan
    d.satz("Morph, nein, nimm die andere", False)
    assert not d.stopp.is_set() and d.werkzeuge._erst_zuruf and "nimm die andere" in d.alltag.vorgemerkt[0][1]
    d.werkzeuge.darf_ablauf = "Rechnung"
    d.satz("Morph, nein, nimm die dritte", False)
    assert d.stopp.is_set() and "nimm die dritte" in d.alltag.vorgemerkt[0][1]
    ende.set()


class Redner:
    an, stumm, zeigt_mit = True, False, True

    def __init__(self):
        self.gesagt, self.spricht = [], threading.Event()

    def sage(self, satz, zeige=None):
        self.gesagt.append(satz)

    def still(self):
        pass

    def vorbereiten(self, satz):
        pass


def lektion(monkeypatch, schritte, frage_s=0.3):
    monkeypatch.setattr(werkzeuge, "WEITER_FRAGE_S", frage_s)
    monkeypatch.setattr(werkzeuge, "LESEN_S", 0.001)
    w = tor()
    w.mund = Redner()
    w.gefragt = []
    w.frage_weiter = lambda: w.gefragt.append(time.monotonic())
    monkeypatch.setattr(w, "_sprich_einmal", lambda satz, m: (w.mund.sage(satz), time.sleep(0.05), not w.dazwischen.is_set())[2])
    faden = threading.Thread(target=lambda: w.runde([at.ruf("erklaere", schritte=schritte, frage="Klar?")]), daemon=True)
    return w, faden


def warte(b, s=5):
    bis = time.monotonic() + s
    while not b() and time.monotonic() < bis:
        time.sleep(0.005)
    return b()


def test_wer_mitredet_hat_das_steuer(monkeypatch):
    w, faden = lektion(monkeypatch, [{"satz": "Das ist das Triebwerk.", "formen": [TURBINE]}, {"satz": "Vorne sitzt der Fan."}, {"satz": "Hinten die Turbine."}])
    faden.start()
    assert warte(lambda: w.mund.gesagt)
    w.verweile()
    w.modell_aendern("drehe")
    assert warte(lambda: w.gefragt) and w.mund.gesagt == ["Das ist das Triebwerk."]  # er wartet und fragt einmal
    time.sleep(0.5)
    assert len(w.gefragt) == 1 and faden.is_alive()
    assert w.geh_weiter()
    faden.join(5)
    assert w.mund.gesagt == ["Das ist das Triebwerk.", "Vorne sitzt der Fan.", "Hinten die Turbine."]


def test_redet_er_nicht_hinein_laeuft_alles_durch(monkeypatch):
    w, faden = lektion(monkeypatch, [{"satz": "Eins."}, {"satz": "Zwei."}])
    faden.start()
    faden.join(5)
    assert w.mund.gesagt == ["Eins.", "Zwei."] and not w.gefragt and not w.geh_weiter()


def test_zoom_auf_ein_teil_bringt_die_schritte_nicht_durcheinander(monkeypatch):
    """Die Nummer des Teils überschrieb die Nummer des Schritts: falscher Satz oder "list index out of range"."""
    saetze = ["Das ist das Triebwerk.", "Hinten sitzt die Turbine.", "Vorne der Fan."]
    w, faden = lektion(monkeypatch, [{"satz": saetze[0], "formen": [TURBINE]}, {"satz": saetze[1], "hebe": [{"name": "werk", "hervor": ["Turbine"], "zoom": True}]}, {"satz": saetze[2], "hebe": [{"name": "werk", "hervor": ["Fan"], "zoom": True}]}])
    faden.start()
    faden.join(8)
    assert w.mund.gesagt == saetze


def test_ohne_antwort_endet_die_erklaerung_leise(monkeypatch):
    monkeypatch.setattr(werkzeuge, "WEITER_ENDE_S", 0.2)
    w, faden = lektion(monkeypatch, [{"satz": "Eins."}, {"satz": "Zwei."}], 0.1)
    w.unterbrochen = w.stopp.set
    faden = threading.Thread(target=lambda: pytest.raises(werkzeuge.Gestoppt, w.runde, [at.ruf("erklaere", schritte=[{"satz": "Eins."}, {"satz": "Zwei."}], frage="Klar?")]), daemon=True)
    faden.start()
    assert warte(lambda: w.mund.gesagt)
    w.verweile()
    faden.join(5)
    assert not faden.is_alive() and w.mund.gesagt == ["Eins."]


def test_die_stelle_eines_fehlers_steht_im_protokoll():
    try:
        [][1]
    except IndexError as e:
        assert stelle(e).startswith("test_zuruf.py:")


@pytest.mark.parametrize(("satz", "was"), [("Mach den Hefe-Teil rot bitte", ("hefe teil", "rot")), ("Kannst du bitte die Liste blau machen", ("liste", "blau")), ("Paint the box green", ("box", "mint")), ("Mach das Licht aus", None), ("Mach den Text fett", None)])
def test_farbe_als_fester_befehl(satz, was):
    assert farbe_befehl(norm(satz)) == was


@pytest.mark.parametrize(("was", "name"), [("hefe", "ablauf"), ("hefe teil", "ablauf"), ("zutaten", "zutaten"), ("hefe braucht wärme", "merke")])
def test_nur_das_genannte_wird_gefaerbt_und_alles_bleibt_an_seinem_ort(was, name):
    w = tor()
    w._w_zeichne([{"form": "tafel", "text": "Brot"}, NETZ, MERKE, LISTE])
    vorher = da(w)
    w.buehne.post.clear()
    assert w.faerbbar(was) and w.faerbe(was, "rot")
    nachher = da(w)
    assert {n: feld(f) for n, f in nachher.items()} == {n: feld(f) for n, f in vorher.items()} and not gesendet(w, "wischen")
    f = nachher[name]
    assert [k.get("farbe") for k in f["kaesten"]] == ["rot", None] if name == "ablauf" else f["farbe"] == "rot"
    assert [n for n in nachher if nachher[n]["nr"] != vorher[n]["nr"]] == [name]


def test_ein_teil_des_modells_wird_gefaerbt():
    w = tor()
    w._w_zeichne([TURBINE])
    assert w.faerbe("turbine", "rot") and [t.get("farbe") for t in da(w)["werk"]["teile"]] == [None, None, "rot"]
    assert not w.faerbbar("spotify") and not w.faerbe("spotify", "rot")


@pytest.mark.parametrize("satz", ["Welches Mikrofon benutzt du gerade?", "Über welches Mikrofon hörst du mich?", "Was für ein Mikrofon ist das?", "Which microphone are you using right now?"])
def test_nach_dem_mikrofon_fragt_man_verschieden(satz):
    assert verstehe(satz).art == "mikrofon" and verstehe("Welches Mikrofon soll ich kaufen?").art == "frei"


def test_wisch_das_bild_weg_braucht_kein_claude():
    assert verstehe("Wisch, die Karte weg.").art == "wischen" and verstehe("Wisch die Karte von Tom weg").art == "frei"


def test_mach_die_hefe_rot_geht_ohne_claude(bau):  # noqa: F811
    d = bau()
    d.werkzeuge.neues_bild()
    d.werkzeuge._w_zeichne([{"form": "tafel", "text": "Brot"}, NETZ, MERKE])
    d.satz("Mach die Hefe rot", True)
    fertig(d)
    assert d.claude.auftraege == [] and da(d.werkzeuge)["ablauf"]["kaesten"][0]["farbe"] == "rot"
    d.satz("Mach den Ordner rot", True)
    fertig(d)
    assert d.claude.auftraege == ["Mach den Ordner rot"]


@pytest.mark.parametrize("antwort", ["Weiter", "Ja", "Ja, mach weiter"])
def test_auf_weiter_genuegt_ein_ja_ohne_taste(bau, monkeypatch, antwort):  # noqa: F811
    monkeypatch.setattr(werkzeuge, "WEITER_FRAGE_S", 0.1)
    d = bau()
    d.mund = d.werkzeuge.mund = Redner()
    d.werkzeuge.frage_weiter, d.werkzeuge.unterbrochen = d.alltag.frage_weiter, d.leise_halt
    w = d.werkzeuge
    w.neues_bild()
    monkeypatch.setattr(w, "_sprich_einmal", lambda satz, m: (w.mund.sage(satz), time.sleep(0.05))[1] is None)
    d.arbeit = threading.Thread(target=lambda: w.runde([at.ruf("erklaere", schritte=[{"satz": "Eins.", "formen": [TURBINE]}, {"satz": "Zwei."}], frage="Klar?")]), daemon=True)
    d.arbeit.start()
    assert warte(lambda: "Eins." in d.mund.gesagt)
    d.satz("Dreh es", True)
    assert warte(lambda: "Weiter?" in d.mund.gesagt) and "Zwei." not in d.mund.gesagt
    d.alltag.stimme_fertig()
    d._wach_bis = time.monotonic() + 5
    d.satz(antwort, False)
    d.arbeit.join(5)
    assert not d.arbeit.is_alive() and d.mund.gesagt[-1] == "Zwei." and d.claude.auftraege == []


def erklaert(w, *schritte, **mehr):
    w.mund = Redner()
    w._sprich_einmal = lambda satz, m: True
    return text(w.runde([at.ruf("erklaere", schritte=list(schritte), frage="Klar?", **mehr)])[0])


def test_eine_rueckfrage_bleibt_an_derselben_tafel():
    w = tor()
    erklaert(w, {"satz": "So geht Brot.", "formen": [NETZ]}, {"satz": "Das merken.", "formen": [MERKE]}, titel="Brot")
    vorher = da(w)
    w.buehne.post.clear()
    w.wische_fluechtige("Und was macht die Hefe genau?")
    erklaert(w, {"satz": "Sie macht Gas.", "hebe": [{"name": "ablauf"}]}, {"satz": "Dazu braucht sie das.", "formen": [LISTE]}, titel="Hefe")
    nachher = da(w)
    assert not gesendet(w, "wischen") and feld(nachher["tafel"]) == feld(vorher["tafel"])
    assert gesendet(w, "verlege") and not gesendet(w, "zeichne")[1:]  # was dasteht, macht Platz: Es gleitet, neu gezeichnet wird es nicht
    assert all(nachher[n]["gr"] > 0.8 * vorher[n]["gr"] for n in vorher if n != "tafel")  # und bleibt so gut zu lesen
    assert "zutaten" in nachher and gesendet(w, "hebe")[0]["ziele"][0]["name"] == "ablauf"


@pytest.mark.parametrize(("satz", "weiter"), [("Erklär mir das genauer", True), ("Erklär mir die Hefe", True), ("Und warum?", True), ("Erkläre mir bitte die Mitose", False), ("Explain photosynthesis", False), ("Wie funktioniert ein Motor?", False)])
def test_ob_eine_erklaerung_weitergeht_oder_neu_beginnt(satz, weiter):
    w = tor()
    w._w_zeichne([NETZ])
    w.wische_fluechtige(satz)
    assert w._zur_tafel is weiter


def test_ein_neues_thema_beginnt_auf_leerer_tafel():
    w = tor()
    erklaert(w, {"satz": "So geht Brot.", "formen": [NETZ]}, titel="Brot")
    w.wische_fluechtige("Erklär mir die Französische Revolution")
    erklaert(w, {"satz": "Es begann 1789.", "formen": [{"form": "kasten", "name": "beginn", "text": "1789"}]}, titel="Revolution")
    assert "ablauf" not in da(w) and "beginn" in da(w)


def test_ist_die_tafel_voll_kommt_das_gezeigte_mit():
    w = tor()
    viele = [{"form": "liste", "name": f"l{i}", "text": f"Liste {i}", "eintraege": ["eins", "zwei", "drei"]} for i in range(5)]
    erklaert(w, {"satz": "Alles.", "formen": viele[:3]}, {"satz": "Mehr.", "formen": viele[3:]}, titel="Voll")
    w.wische_fluechtige("Und was heisst das zweite dort?")
    erklaert(w, {"satz": "Das hier.", "hebe": [{"name": "l1"}], "formen": [MERKE]}, titel="Zwei")
    assert {"l1", "merke"} <= set(da(w)) and "l3" not in da(w)


# -- er fällt niemandem ins Wort ------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("satz", "wie"), [("Dreh es langsamer", "langsamer"), ("Drehe es schneller", "schneller"), ("Dreh das Modell bitte viel schneller", "viel schneller"), ("Es dreht sich zu schnell", "langsamer"),
                                           ("Dreh es nicht so schnell", "langsamer"), ("Kannst du es etwas langsamer drehen?", "langsamer"), ("Dreh es normal", "normal"), ("Spin it much slower", "viel langsamer"), ("Dreh es", "")])
def test_wie_schnell_es_sich_dreht(satz, wie):
    b = verstehe(satz)
    assert (b.art, b.teile) == ("raum", ("drehe", wie)) and verstehe("Dreh die Musik langsamer").art == "frei"


def test_das_drehtempo_bleibt_und_ein_blosses_langsamer_genuegt(bau):  # noqa: F811
    d = bau()
    w = d.werkzeuge
    w.neues_bild()
    w._w_zeichne([TURBINE])
    d.satz("Langsamer", True)  # noch hat sich nichts gedreht: gewöhnlicher Satz
    fertig(d)
    assert d.claude.auftraege == ["Langsamer"]
    w._w_zeichne([TURBINE])
    vorher = len(d.claude.auftraege)
    for s in ("Dreh es", "Langsamer", "Dreh es viel langsamer", "Noch langsamer bitte"):
        d.satz(s, True)
    dreh = [p.get("tempo") for p in w.buehne.post if p.get("drehe")]
    assert dreh == [None, 0.62, 0.25, 0.2] and da(w)["werk"]["tempo"] == 0.2 and len(d.claude.auftraege) == vorher
    d.satz("Dreh es normal schnell", True)
    assert da(w)["werk"]["tempo"] == 1.0


class Ohr:
    def __init__(self):
        self.erkennt_taste, self.zuhoeren, self._a, self._nr, self.begonnen, self._unterwegs = threading.Event(), threading.Event(), None, 0, {}, 0
        self.zuhoeren.set()

    def nimmt_auf(self, nr):
        return self._a == nr

    def redet(self):
        return self._a is not None


def hoert(bau):  # noqa: F811
    d = bau()
    d.mund = d.werkzeuge.mund = Redner()
    d.ohr = Ohr()
    return d


def test_faellt_sein_name_ist_er_mitten_im_satz_still_und_bleibt_es(bau):  # noqa: F811
    d = hoert(bau)
    stille = []
    d.mund.still = lambda: stille.append(1)
    d.mund.spricht.set()
    d.ohr._a = 7
    assert not d.gerufen("Ja das finde ich auch", 7, False) and not d.redet_er()
    assert d.gerufen("Morph, was heisst", 7, False) and stille and d.redet_er()
    assert d.gerufen("Morph, was heisst das", 7, False) and len(stille) == 1
    d.ohr._a = None  # fertig geredet
    assert not d.redet_er()


def test_aus_dem_lautsprecher_gilt_sein_name_auch_hinten_ausser_er_sagte_ihn_selbst(bau):  # noqa: F811
    d = hoert(bau)
    d.mund.spricht.set()
    d.ohr._a = 3
    d.mund.gesagt = [(time.monotonic(), "Die Hefe macht Gas.")]
    assert d.gerufen("die Hefe macht Gas Morph was", 3, True) and not hoert(bau).gerufen("die Hefe macht Gas Morph was", 3, False)
    e = hoert(bau)
    e.ohr._a = 3
    e.mund.gesagt = [(time.monotonic(), "Sagen Sie einfach Morph, stopp.")]
    assert not e.gerufen("sagen Sie einfach Morph stopp", 3, True)


def test_waehrend_einer_karte_entscheidet_nur_der_ganze_satz(bau):  # noqa: F811
    d = hoert(bau)
    d.ohr._a = 3
    d.freigabe.offen = True
    assert not d.gerufen("Morph, was", 3, False) and not d.redet_er()


def test_nach_dem_namen_allein_wartet_er_auf_den_satz(bau):  # noqa: F811
    d = hoert(bau)
    d.satz("Morph", False)
    assert d.redet_er()
    d.satz("Dreh es", False)
    assert not d.redet_er()
    fertig(d)


def test_der_satz_nach_seinem_namen_gilt_auch_wenn_er_davor_selbst_zu_hoeren_war(bau):  # noqa: F811
    d = hoert(bau)
    d._spricht_nr = d._satz_nr = 5
    d.satz("und die Hefe macht Gas Morph, was heisst das genau", False, eigen=True, nr=5)
    fertig(d)
    assert d.claude.auftraege == ["was heisst das genau"]


def test_der_mund_laesst_ausreden_und_sagt_es_danach(monkeypatch):
    from types import SimpleNamespace as N

    from dirigent import mund
    m = mund.Mund("", None, N(reicht=lambda n: False), an=True)
    laut, redet, gezeigt = [], [True], []
    m._windows = lambda satz, runde, beginnt=lambda: None: (beginnt(), laut.append(satz))
    m.warte = lambda: redet[0]
    m.sage("Der Bericht ist fertig.", zeige=gezeigt.append)
    assert warte(lambda: gezeigt) and not laut  # zu lesen ist es schon
    redet[0] = False
    assert warte(lambda: laut) and gezeigt == ["Der Bericht ist fertig."]
    redet[0] = True
    m.sage("Das hört niemand mehr.")
    time.sleep(0.1)
    m.still()
    redet[0] = False
    time.sleep(0.2)
    assert len(laut) == 1


def test_wartet_sein_satz_noch_ist_es_nicht_die_eigene_stimme(bau):  # noqa: F811
    d = bau("immer")
    d.mund = d.werkzeuge.mund = Redner()
    d.mund.spricht.set()
    d.satz("Fass bitte die Vorlesung zusammen", False)
    assert d.claude.auftraege == []
    d.mund.wartet = True
    d.satz("Fass bitte die Vorlesung zusammen", False)
    fertig(d)
    assert d.claude.auftraege == ["Fass bitte die Vorlesung zusammen"]


def test_das_ohr_horcht_schon_mitten_im_satz_auf_seinen_namen(monkeypatch):
    import test_schnellstart as s
    rufe = []
    echt = s.ohr.Ohr

    class Horcht(echt):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.horcht, self.gerufen = lambda: True, lambda text, nr, hall: rufe.append((self._uhr.t, text, nr, hall)) or len(rufe) > 1

        def _mit(self, *a):
            super()._mit(*a)
            if (job := self._weck_job) is not None:
                self._weck_job = None
                self._weck_erkennen(job)
    monkeypatch.setattr(s.ohr, "Ohr", Horcht)
    s.ohr_mit([(0.05, False)] * 100 + s.STILL)
    assert len(rufe) == 2 and rufe[0][0] - 500.0 < 0.7 and rufe[1][0] - rufe[0][0] < 0.7  # nach dem Ja fragt es nicht weiter
    rufe.clear()
    Horcht.horcht_nie = True
    monkeypatch.setattr(Horcht, "__init__", echt.__init__)
    s.ohr_mit([(0.05, False)] * 100 + s.STILL)
    assert not rufe  # arbeitet und spricht er nicht, kostet es nichts
