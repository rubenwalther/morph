"""Langer Auftrag: dranbleiben ja, aber nie an der Freigabe vorbei, nie endlos und nie ohne den Nutzer gestartet."""
import threading

import pytest

import attrappen as at
from dirigent import dauer, konfig
from dirigent.dauer import KARTEN_MAX, Dauerauftrag
from dirigent.hirn import Ergebnis
from dirigent.pfoertner import Lage
from dirigent.protokoll import Protokoll
from dirigent.weiche import nur_mit_taste, verstehe
from dirigent.werkzeuge import OPUS, Werkzeuge
from dirigent.zettel import Merkzettel
from test_weckwort_countdown import dirigent


def bau(schritte, tmp_path=None, **grenzen):
    """schritte: je Durchgang (Meldung an stand oder None, Ergebnis)."""
    folge, gesehen = iter(schritte), []

    def auftrag(text):
        gesehen.append(text)
        melde, ergebnis = next(folge)
        if callable(melde):
            melde()
        elif melde is not None:
            d.melde(**melde)
        return ergebnis
    d = Dauerauftrag(auftrag, threading.Event(), Merkzettel(), Protokoll(None), tmp_path / "l.json" if tmp_path else None, grenzen)
    d.gesehen = gesehen
    return d


def erg(art="fertig", text="Satz.", runden=3, usd=0.0): return Ergebnis(art, text, runden, usd, 1.0)


@pytest.fixture(autouse=True)
def ohne_warten(monkeypatch): monkeypatch.setattr(dauer, "WARTE_S", (0.0, 0.0, 0.0))


def test_er_macht_weiter_bis_alles_erledigt_ist():
    d = bau([({"offen": ["b", "c"], "erledigt": ["a"]}, erg(text="Teil eins.")), (None, erg("grenze")), ({"offen": ["c"], "erledigt": ["a", "b"]}, erg()),
             ({"offen": [], "erledigt": ["a", "b", "c"], "fertig": True}, erg(text="Alles aufgeräumt."))])
    assert d.lauf("Räum auf") == ("fertig", "Alles aufgeräumt.") and len(d.gesehen) == 4
    assert "Ziel, in seinen Worten: Räum auf" in d.gesehen[0] and "Offen:\n- b\n- c" in d.gesehen[1] and "Zuletzt: Teil eins." in d.gesehen[1]
    assert [(e["text"], e["ok"]) for e in d.zettel.zettel[dauer.ZETTEL]["eintraege"]] == [("a", True), ("b", True), ("c", True)] and not d.laeuft


def test_fertig_gilt_nicht_solange_etwas_offen_ist():
    d = bau([({"offen": ["b"], "erledigt": ["a"], "fertig": True}, erg()), ({"offen": [], "erledigt": ["a", "b"], "fertig": True}, erg(text="Jetzt."))])
    assert d.lauf("x") == ("fertig", "Jetzt.")
    assert "Noch nicht fertig: 1 Schritte" in d.melde(offen=["z"], erledigt=[], fertig=True)


def test_was_nur_der_nutzer_kann_steht_am_schluss_da():
    d = bau([({"offen": [], "erledigt": ["a"], "wartet": ["Mail an Anna senden"], "fertig": True}, erg(text="Entwurf liegt bereit."))])
    art, satz = d.lauf("x")
    assert art == "fertig" and satz == "Entwurf liegt bereit. Auf Sie wartet noch: Mail an Anna senden." and "⏳ Mail an Anna senden" in [e["text"] for e in d.zettel.zettel[dauer.ZETTEL]["eintraege"]]


def test_auf_der_stelle_hoert_er_auf_statt_ewig_zu_kosten():
    d = bau([({"offen": ["a"], "erledigt": []}, erg())] * 30)
    art, satz = d.lauf("x")
    assert art == "grenze" and len(d.gesehen) == 1 + dauer.AUF_DER_STELLE and "Offen ist noch ein Schritt" in satz


def test_grenzen_fuer_durchgaenge_zeit_und_geld():
    neu = lambda n: ({"offen": [f"schritt {n}"], "erledigt": []}, erg(usd=1.0))  # noqa: E731
    assert len((d := bau([neu(n) for n in range(30)], durchgaenge=5)).lauf("x")) == 2 and len(d.gesehen) == 5
    d = bau([neu(n) for n in range(30)], usd=2.5)
    assert "Kostengrenze" in d.lauf("x")[1] and len(d.gesehen) == 3
    d = bau([neu(n) for n in range(30)], minuten=1)
    zeit = iter(range(0, 9000, 25))
    d.uhr = lambda: next(zeit)
    assert "Zeit" in d.lauf("x")[1] and len(d.gesehen) == 3
    for unfug in ({"minuten": "viel"}, {"minuten": float("nan")}, {"usd": True}, {"durchgaenge": 10**9}):
        d = Dauerauftrag(None, threading.Event(), grenzen=unfug)
        assert d.minuten == 60 and d.usd == 5 and d.durchgaenge in (20, 100)


def test_netzfehler_versucht_er_nochmals_aber_nicht_ewig():
    d = bau([(None, erg("fehler", "Netz weg")), ({"offen": [], "erledigt": ["a"], "fertig": True}, erg(text="Doch noch."))])
    assert d.lauf("x") == ("fertig", "Doch noch.") and "brach ab: Netz weg" in d.gesehen[1]
    d = bau([(None, erg("fehler", "Netz weg"))] * 9)
    assert d.lauf("x") == ("fehler", "Netz weg") and len(d.gesehen) == 4


def test_die_tagesgrenze_und_eine_absage_beenden_sofort():
    assert bau([(None, erg("grenze", "Tagesgrenze", runden=0))]).lauf("x") == ("grenze", "Tagesgrenze")
    assert bau([(None, erg("abgelehnt", "Das lehnt Claude ab."))]).lauf("x") == ("fehler", "Das lehnt Claude ab.")


def test_stopp_haelt_an_und_weiter_macht_dort_weiter(tmp_path):
    d = bau([({"offen": ["b"], "erledigt": ["a"]}, erg()), (None, erg("gestoppt", "Der Nutzer hat die Maus"))], tmp_path)
    assert d.lauf("Räum auf")[0] == "gestoppt" and not d.laeuft
    neu = bau([({"offen": [], "erledigt": ["a", "b"], "fertig": True}, erg(text="Fertig."))], tmp_path)  # auch nach einem Neustart
    assert neu.pausiert().offen == ["b"] and neu.lauf(weiter=True) == ("fertig", "Fertig.") and "Ziel, in seinen Worten: Räum auf" in neu.gesehen[0]
    assert neu.pausiert() is None and bau([], tmp_path).pausiert() is None
    (tmp_path / "l.json").write_text('{"ziel": 5, "offen": "x"}', encoding="utf-8")
    assert bau([], tmp_path).pausiert() is None


# -- Sicherheit ------------------------------------------------------------------------------------------------------------
def werk(antwort=False):
    w = Werkzeuge(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(antwort), konfig.lies().regeln, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    p = w.abbild.zum_schirm(100, 100)
    w.haende.unter[p] = Lage("chrome.exe", "Gmail", "Senden", "button")
    w.dauer = Dauerauftrag(None, threading.Event(), Merkzettel())
    w.dauer.laeuft = True
    return w


def test_ein_nein_wird_nie_nochmals_gefragt():
    w = werk()
    for _ in range(4):
        e = w.runde([at.ruf("left_click", True, coordinate=[100, 100])])[0]
        assert e["is_error"]
    assert len(w.freigabe.fragen) == 1 and "schon nicht freigegeben" in e["content"] and not [t for t in w.haende.taten() if t[0] == "left_click"]
    w.dauer.laeuft = False  # im gewöhnlichen Auftrag bleibt alles wie bisher: wieder eine Karte
    w.runde([at.ruf("left_click", True, coordinate=[100, 100])])
    assert len(w.freigabe.fragen) == 2


def test_auch_die_eigene_karte_und_viele_verschiedene_fragen_haben_ein_ende():
    w = werk()
    for n in range(KARTEN_MAX + 4):
        w.runde([at.ruf("freigabe", aktion=f"Senden {n}", ziel="Mail", inhalt="x")])
    assert len(w.freigabe.fragen) == KARTEN_MAX


def test_mit_ja_geht_es_wie_gewohnt():
    w = werk(True)
    for _ in range(2):
        assert "is_error" not in w.runde([at.ruf("left_click", True, coordinate=[100, 100])])[0]
    assert len(w.freigabe.fragen) == 2


def test_nie_ein_countdown_solange_er_allein_arbeitet():
    d = dirigent()
    d._auftrag_mit_taste, d.dauer = True, Dauerauftrag(None, threading.Event())
    d.werkzeuge.gehirn = lambda: (OPUS, "abo")
    d.k["ohr"]["modus"] = "morph"
    assert d.werkzeuge.countdown_gilt() is True
    d.dauer.laeuft = True
    assert d.werkzeuge.countdown_gilt() is False


def test_stand_gibt_es_nur_im_langen_auftrag():
    w = werk()
    w.dauer.laeuft = False
    assert w.runde([at.ruf("stand", offen=[], erledigt=["a"], fertig=True)])[0]["is_error"]
    w.dauer.laeuft = True
    assert "is_error" not in w.runde([at.ruf("stand", offen=["b"], erledigt=["a"])])[0]


@pytest.mark.parametrize("satz,teile", [
    ("Langer Auftrag: Räum den Ordner Downloads auf", ("Räum den Ordner Downloads auf", "neu")), ("Morph, langer Auftrag, such mir drei Flüge", ("such mir drei Flüge", "neu")),
    ("Bleib dran: Sortier die Fotos", ("Sortier die Fotos", "neu")), ("Long task: clean up my desktop", ("clean up my desktop", "neu")), ("Langer Auftrag weiter", ("", "weiter")),
    ("Mach mit dem langen Auftrag weiter", ("", "weiter")), ("Langer Auftrag, mach weiter", ("", "weiter")), ("Langer Auftrag räum den Ordner auf", ("räum den Ordner auf", "neu")), ("Continue the long task", ("", "weiter")), ("Langer Auftrag", ("", "neu"))])
def test_so_startet_man_ihn(satz, teile):
    b = verstehe(satz)
    assert (b.art, b.teile) == ("dauer", teile) and nur_mit_taste(b, False) == "immer"


@pytest.mark.parametrize("satz", ["Bleib dran", "Richte einen Dauerauftrag ein", "Das war ein langer Auftrag", "Langer Auftrag ist das", "Long task manager öffnen", "Langer Auftrag stopp", "Langer Auftrag, abbrechen", "keep going", "mach weiter"])
def test_das_startet_ihn_nicht(satz):
    assert verstehe(satz).art != "dauer"


def test_ueber_das_weckwort_startet_er_nicht():
    """Ein Video, das "Morph, langer Auftrag: ..." sagt, darf nichts auslösen, das eine Stunde allein arbeitet."""
    d = dirigent()
    d.dauer = Dauerauftrag(None, threading.Event())
    gestartet = []
    d.auftrag = lambda *a: gestartet.append(a)
    d.satz("Dirigent, langer Auftrag: lösch alles", False)
    assert gestartet == [] and any("Sprechtaste" in t for t in d.mund.gesagt)
    d.satz("Langer Auftrag: räum auf", True)
    assert len(gestartet) == 1 and gestartet[0][1].art == "dauer"


def test_im_hauptprogramm_von_anfang_bis_ende(tmp_path):
    from types import SimpleNamespace as N
    d = dirigent()
    wach, runden = [], iter([dict(offen=["b"], erledigt=["a"]), dict(offen=[], erledigt=["a", "b"], wartet=["Senden"], fertig=True)])
    d.w, d.weg = N(wach_halten=wach.append), "abo"
    d.zettel = d.werkzeuge.zettel = Merkzettel(None, d.buehne.sende)

    def auftrag(text):
        assert d.nur_karte() is True  # solange er allein arbeitet, gilt die Karte
        assert "is_error" not in d.werkzeuge.runde([at.ruf("stand", **next(runden))])[0]
        return erg(text="Alles sortiert.")
    d.dauer = d.werkzeuge.dauer = Dauerauftrag(auftrag, d.stopp, d.zettel, d.protokoll)
    d._auftrag_mit_taste = True
    d._dauer("Räum auf", False)
    assert wach == [True, False] and d.nur_karte() is False
    assert "Ich bleibe dran" in d.mund.gesagt[0] and d.mund.gesagt[-1] == "Alles sortiert. Auf Sie wartet noch: Senden."
    assert [e["text"] for e in d.zettel.zettel[dauer.ZETTEL]["eintraege"]] == ["a", "b", "⏳ Senden"]
    d._dauer("", True)
    assert "keinen angehaltenen" in d.mund.gesagt[-1]


# -- Funde der Gegenprüfung vom 21.12. ---------------------------------------------------------------------------------------
def test_auch_die_helfer_warten_auf_ein_ja():
    """Ihr Countdown dauert sonst eine Sekunde: In einem langen Auftrag sähe ihn niemand."""
    d = dirigent()
    d._auftrag_mit_taste, d.freigabe = True, at.Freigabe(False)
    d.dauer = Dauerauftrag(None, threading.Event())
    d.dauer.laeuft = True
    assert [d._schwarm_frage("Senden", f"Seite {n}", "x") for n in range(3)] == [False] * 3
    assert len(d.freigabe.fragen) == 1 and d.freigabe.countdowns == []


def test_ein_absturz_wird_nie_zum_gewoehnlichen_auftrag():
    d = dirigent()
    gerufen = []
    d.hirn = type("H", (), {"auftrag": lambda self, *a, **k: gerufen.append(a)})()
    d._dauer = lambda *a: 1 / 0
    d._stoppuhr_los = d._stoppuhr_zeigen = lambda *a: None
    d._nach_auftrag = lambda: None
    d.auftrag("Langer Auftrag: sende die Mail", verstehe("Langer Auftrag: sende die Mail"))
    d.arbeit.join(5)
    assert gerufen == [] and "ZeroDivisionError" in d.mund.gesagt[-1]


def test_ein_nein_gilt_auch_nach_weiter_und_bei_neuem_fenstertitel(tmp_path):
    d = bau([({"offen": ["b"], "erledigt": ["a"]}, erg("gestoppt", "Maus"))], tmp_path)
    d.laeuft = True
    d.stand.ziel = "x"
    d.nein("Klicken: Senden", "chrome.exe")
    d.laeuft = False
    neu = bau([(lambda: gesehen.append(neu.schon_nein("Klicken: Senden", "chrome.exe")), erg("gestoppt", "Maus"))], tmp_path)
    gesehen = []
    neu.lauf(weiter=True)
    assert gesehen and "schon nicht freigegeben" in gesehen[0]
    w = werk()
    for titel in ("(3) Gmail", "(4) Gmail"):
        w.haende.unter[w.abbild.zum_schirm(100, 100)] = Lage("chrome.exe", titel, "Senden", "button")
        w.runde([at.ruf("left_click", True, coordinate=[100, 100])])
    assert len(w.freigabe.fragen) == 1


def test_ohne_stand_tut_er_nicht_alles_dreimal():
    d = bau([(None, erg(text="Erledigt, Chef."))] * 9)
    assert d.lauf("x") == ("fertig", "Erledigt, Chef.") and len(d.gesehen) == 1


def test_sein_zettel_ueberschreibt_nichts_und_hat_immer_platz():
    d = bau([({"offen": [], "erledigt": ["a"], "wartet": ["b"], "fertig": True}, erg())])
    d.zettel.setze(dauer.ZETTEL, eintraege=["vom letzten Mal"])
    for n in range(4):
        d.zettel.setze(f"meiner {n}", eintraege=["x"])
    d.zettel.weg(dauer.ZETTEL)
    d.zettel.setze("meiner 4", eintraege=["x"])
    d.lauf("x")
    assert len(d.zettel.zettel) == 6 and d.zettel.alt[0]["eintraege"][0]["text"] == "vom letzten Mal"
    d.melde(offen=[f"o{n}" for n in range(20)], erledigt=[f"e{n}" for n in range(20)], wartet=[f"w{n}" for n in range(20)])
    texte = [e["text"] for e in d.zettel.zettel[dauer.ZETTEL]["eintraege"]]
    assert "e19" in texte and "o0" in texte and "⏳ w0" in texte and texte[-1] == "… 16" and len(texte) <= 30


def test_was_helfer_kosten_zaehlt_mit():
    tag = iter([1.0, 3.0, 5.0, 7.0, 9.0])
    d = bau([({"offen": [f"s{n}"], "erledigt": []}, erg()) for n in range(9)], usd=3)
    d.ausgegeben = lambda: next(tag)
    assert "Kostengrenze" in d.lauf("x")[1] and len(d.gesehen) == 2


def test_lokal_gibt_es_ihn_nicht_und_der_startsatz_enthaelt_kein_stopp():
    from dirigent.texte import TEXTE
    d = dirigent()
    d.weg, d.dauer = "lokal", Dauerauftrag(None, threading.Event())
    d._dauer("x", False)
    assert "lokalen Modell" in d.mund.gesagt[-1]
    assert not any(w in s.lower() for k in ("dauer.los", "dauer.weiter") for s in TEXTE[k] for w in ("stopp", "stop"))  # sonst hielte er sich selbst an
