"""Langer Auftrag: dranbleiben ja, aber nie an der Freigabe vorbei, nie endlos und nie ohne den Nutzer gestartet."""
import threading

import pytest

import attrappen as at
from dirigent import dauer, konfig, texte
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
    d = bau([({"offen": [], "erledigt": ["a", "b"], "wartet": ["Mail an Anna senden"], "fertig": True}, erg(text="Entwurf liegt bereit."))])
    art, satz = d.lauf("x")
    assert art == "fertig" and satz == "Entwurf liegt bereit. Auf Sie wartet noch: Mail an Anna senden." and "⏳ Mail an Anna senden" in [e["text"] for e in d.zettel.zettel[dauer.ZETTEL]["eintraege"]]


def test_auf_der_stelle_hoert_er_auf_statt_ewig_zu_kosten():
    d = bau([({"offen": ["a"], "erledigt": []}, erg())] * 30)
    art, satz = d.lauf("x")
    assert art == "grenze" and len(d.gesehen) == 1 + dauer.AUF_DER_STELLE and "Offen ist noch ein Schritt" in satz


@pytest.mark.parametrize("wie, durchgaenge", [("danach", 1), ("neben", 2)])
def test_wartet_das_programm_daneben_dreht_er_keine_leeren_durchgaenge(wie, durchgaenge):
    """Vorher sagte zuschauen «Der Auftrag ist damit zu Ende», die Durchgänge sagten «Machen Sie weiter», bis «Ich komme nicht weiter» kam."""
    def wartet():
        d.melde(offen=["Einrichten"], erledigt=["Heruntergeladen"])
        d.wartet_auf = wie
    d = bau([(wartet, erg(text="Ich melde mich."))] * 5)
    assert d.lauf("Installier das Programm und richte es ein") == ("fertig", "Ich melde mich.") and len(d.gesehen) == durchgaenge
    assert d.pausiert().offen == ["Einrichten"]


def test_nach_dem_warten_bekommt_der_neue_auftrag_den_plan_und_nichts_bleibt_liegen(tmp_path):
    d = bau([(dict(offen=["Einrichten"], erledigt=["Heruntergeladen"], wartet=["Lizenz annehmen"]), erg())], tmp_path)
    d.beginne("Installier es und richte es ein ")
    ziel = d.ziel  # so merkt es sich zuschauen.py, auch bevor der erste Plan da ist
    d.werde_lang()
    d.melde(offen=["Einrichten"], erledigt=["Heruntergeladen"], wartet=["Lizenz annehmen"])
    d.lass()
    assert d.uebergib("Etwas anderes") == "" and d.pausiert() is not None
    plan = d.uebergib(ziel)
    assert all(x in plan for x in ("Installier es und richte es ein", "Schon erledigt: Heruntergeladen.", "Noch offen: Einrichten.", "Wartet auf ihn: Lizenz annehmen."))
    assert d.pausiert() is None and d.uebergib(ziel) == ""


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
    d.werkzeuge.gehirn = lambda: (OPUS[0], "abo")
    d.k["ohr"]["modus"] = "morph"
    assert d.werkzeuge.countdown_gilt() is True
    d.dauer.laeuft = True
    assert d.werkzeuge.countdown_gilt() is False


def test_stand_wirkt_nur_wo_er_dranbleiben_darf():
    w = werk()
    w.dauer.laeuft = False
    assert "is_error" not in w.runde([at.ruf("stand", offen=["b", "c"], erledigt=["a"])])[0]  # kein Fehler: Sonst fiele aus, was Claude in derselben Antwort noch vorhat
    assert w.dauer.stand.offen == [] and not w.dauer.dran and w.gerade.zeile() == "2 von 3: b"
    w.dauer.laeuft = True
    assert "is_error" not in w.runde([at.ruf("stand", offen=["b"], erledigt=["a"])])[0]


@pytest.mark.parametrize("satz,teile", [
    ("Langer Auftrag: Räum den Ordner Downloads auf", ("Räum den Ordner Downloads auf", "neu")), ("Morph, langer Auftrag, such mir drei Flüge", ("such mir drei Flüge", "neu")),
    ("Bleib dran: Sortier die Fotos", ("Sortier die Fotos", "neu")), ("Long task: clean up my desktop", ("clean up my desktop", "neu")), ("Langer Auftrag weiter", ("", "weiter")),
    ("Mach mit dem langen Auftrag weiter", ("", "weiter")), ("Langer Auftrag, mach weiter", ("", "weiter")), ("Langer Auftrag räum den Ordner auf", ("räum den Ordner auf", "neu")), ("Continue the long task", ("", "weiter")), ("Langer Auftrag", ("", "neu")),
    ("Langer Auftrag Downloads sortieren", ("Downloads sortieren", "neu")), ("Bleib dran und sortier die Fotos", ("sortier die Fotos", "neu")), ("Starte einen langen Auftrag: räum auf", ("räum auf", "neu")),
    ("Start a long task: clean up", ("clean up", "neu")), ("Langer Auftrag Fotos", ("", "neu"))])
def test_so_startet_man_ihn(satz, teile):
    b = verstehe(satz)
    assert (b.art, b.teile) == ("dauer", teile) and nur_mit_taste(b, False) == "immer"


@pytest.mark.parametrize("satz", ["Bleib dran", "Richte einen Dauerauftrag ein", "Das war ein langer Auftrag", "Langer Auftrag ist das", "Long task manager öffnen", "Langer Auftrag stopp", "Langer Auftrag, abbrechen", "keep going", "mach weiter", "Bleib dran bis zum Schluss bitte", "Was ist ein langer Auftrag?"])
def test_das_startet_ihn_nicht(satz):
    assert verstehe(satz).art != "dauer"


def test_ueber_das_weckwort_startet_er_nicht():
    """Ein Video, das "Morph, langer Auftrag: ..." sagt, darf nichts auslösen, das eine Stunde allein arbeitet."""
    d = dirigent()
    d.dauer = Dauerauftrag(None, threading.Event())
    gestartet = []
    d.auftrag = lambda *a: gestartet.append(a)
    d.satz("Dirigent, langer Auftrag: lösch alles", False)
    assert gestartet == [] and any("Soll ich das tun?" in t for t in d.mund.gesagt)
    d.satz("Langer Auftrag: räum auf", True)
    assert len(gestartet) == 1 and gestartet[0][1].art == "dauer"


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
    d.auftrag("Langer Auftrag weiter", verstehe("Langer Auftrag weiter"))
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
    d = bau([({"offen": [], "erledigt": ["a", "c"], "wartet": ["b"], "fertig": True}, erg())])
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
    d._dauer("Langer Auftrag: x", "x", False)
    assert "lokalen Modell" in d.mund.gesagt[-1]
    assert not any(w in s.lower() for k in ("dauer.weiter", "lang.laenger", "lang.los") for s in TEXTE[k] for w in ("stopp", "stop"))  # sonst hielte er sich selbst an


def test_notstopp_ist_kein_nein():
    d = bau([])
    d.laeuft = True
    d.nein("Senden", "chrome.exe", "stopp")
    d.stopp.set()
    d.nein("Löschen", "chrome.exe")
    d.stopp.clear()
    assert d.stand.nein == [] and d.schon_nein("Senden", "chrome.exe") == "" and d.schon_nein("Löschen", "chrome.exe") == ""


def test_keine_antwort_fragt_spaeter_nochmals_ein_nein_nie():
    d = bau([])
    zeit = [0.0]
    d.uhr, d.laeuft = (lambda: zeit[0]), True
    for n in range(dauer.NOCHMALS_MAX):
        assert d.schon_nein("Senden", "a") == "", n
        d.nein("Senden", "a", "zeit")
        assert "noch nicht geantwortet" in d.schon_nein("Senden", "a") or n == dauer.NOCHMALS_MAX - 1
        zeit[0] += dauer.NOCHMALS_S + 1
    assert "3 Mal nicht geantwortet" in d.schon_nein("Senden", "a")
    d.nein("Löschen", "a")
    zeit[0] += 1e6
    assert "schon nicht freigegeben" in d.schon_nein("Löschen", "a")


def test_niemand_da_dann_kommen_nicht_immer_neue_karten():
    d = bau([])
    zeit = [0.0]
    d.uhr, d.laeuft = (lambda: zeit[0]), True
    for i in range(dauer.OFFEN_MAX):
        d.nein(f"Aktion {i}", "a", "zeit")
    assert "wohl nicht da" in d.schon_nein("Etwas Neues", "a")
    zeit[0] += dauer.NOCHMALS_S + 1
    assert d.schon_nein("Etwas Neues", "a") == ""


def test_grenzen_gelten_auch_nach_einem_fehler():
    d = bau([({"offen": ["b"], "erledigt": []}, erg("fehler", "Netz", usd=9.0)), (None, erg())])
    art, satz = d.lauf("x")
    assert art == "grenze" and len(d.gesehen) == 1 and "5" in satz


def test_helfer_aus_vier_faeden_verlieren_kein_nein(tmp_path):
    d = bau([], tmp_path)
    d.laeuft, d.stand.ziel = True, "x"
    faeden = [threading.Thread(target=lambda i=i: [d.nein(f"{i}-{j}", "helfer") for j in range(40)]) for i in range(4)]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join()
    assert len(d.stand.nein) == 160 and len(d.pausiert().nein) == 160 and len(__import__("json").loads((tmp_path / "l.json").read_text())["nein"]) == 160


@pytest.mark.parametrize("was, grund", [("nichts", "zeit"), ("nein", "nein"), ("stopp", "stopp")])
def test_die_karte_sagt_warum_kein_ja_kam(was, grund):
    import queue
    from dirigent.freigabe import Freigabe
    stopp, post = threading.Event(), queue.Queue()

    class Buehne(at.Buehne):
        def sende(self, d):  # die Antwort kommt, wenn die Karte steht
            super().sende(d)
            if d["art"] == "karte":
                post.put(("nein", True, 0)) if was == "nein" else stopp.set() if was == "stopp" else None
    f = Freigabe(Buehne(), at.Mund(), post, lambda: False, stopp, 0.15, 1, Protokoll(None))
    assert f.frage("Senden", "Gmail", "x") is False and f.grund == grund


def test_eigenes_weckwort_vor_dem_langen_auftrag():
    b = verstehe("Morph, langer Auftrag: räum auf", weckwoerter=["morph"])
    assert (b.art, b.teile) == ("dauer", ("räum auf", "neu"))


def test_wirft_etwas_vor_dem_start_bleibt_er_nicht_haengen():
    d = bau([])
    d.ausgegeben = lambda: 1 / 0
    with pytest.raises(ZeroDivisionError):
        d.lauf("x")
    assert not d.laeuft


def test_kosten_zaehlen_ueber_mitternacht():
    """Die Tagessumme fällt um Mitternacht auf null; was die Helfer davor und danach kosten, zählt trotzdem."""
    summen = iter([10.0, 13.0, 1.5, 3.2])
    d = bau([({"offen": ["b"], "erledigt": []}, erg()), ({"offen": ["c"], "erledigt": ["b"]}, erg()), ({"offen": ["d"], "erledigt": ["b", "c"]}, erg()), (None, erg())])
    d.ausgegeben = lambda: next(summen)
    art, _ = d.lauf("x")
    assert art == "grenze" and len(d.gesehen) == 3  # 3 + 1.5 + 1.7 = 6.2 USD


def test_weiter_ohne_stand_dreht_keine_leeren_runden():
    d = bau([(None, erg(text="Fertig."))])
    d.stand.ziel = "x"
    assert d.lauf(weiter=True) == ("fertig", "Fertig.") and len(d.gesehen) == 1


def test_nur_noch_wartendes_ist_ein_schluss():
    d = bau([({"offen": [], "erledigt": [], "wartet": ["Mail senden"]}, erg(text="Entwurf liegt bereit."))])
    art, satz = d.lauf("x")
    assert art == "fertig" and "Mail senden" in satz and len(d.gesehen) == 1


@pytest.mark.parametrize("kaputt", [{"offen": [1]}, {"nein": ["a"]}, {"nein": [["a", 1]]}])
def test_kaputte_datei_gilt_nicht(tmp_path, kaputt):
    (tmp_path / "l.json").write_text(__import__("json").dumps({"ziel": "x"} | kaputt), encoding="utf-8")
    assert bau([], tmp_path).pausiert() is None


# -- Alles getan, und der Durchgang endete trotzdem nicht mit Claudes Schlusssatz (24.12., 21:07) ------------------------------------------
AUFGEHOERT = "Ich habe nach 80 Aktionen aufgehört, weil ein Auftrag höchstens so viele haben darf. Sagen Sie mir, wie es weitergehen soll."


@pytest.mark.parametrize("sprache", ["de", "en"])
@pytest.mark.parametrize("art, text", [("grenze", AUFGEHOERT), ("fehler", "Das Abo-Kontingent ist gerade aufgebraucht."), ("fehler", "Claude Code meldet: Fehler ohne Text")])
def test_ist_alles_getan_sagt_er_das_und_nicht_woran_der_durchgang_endete(sprache, art, text):
    d = bau([({"offen": ["Boden", "Dach"], "erledigt": ["Tür"]}, erg("grenze", AUFGEHOERT)), ({"erledigt": ["Tür", "Boden", "Dach"], "fertig": True}, erg(art, text))])
    with texte.in_sprache(sprache):
        was, satz = d.lauf("Mal ein Haus")
    assert (was, satz) == ("fertig", {"de": "Es ist alles erledigt, 3 Schritte.", "en": "It's all done, 3 steps."}[sprache])


def test_was_auf_den_nutzer_wartet_steht_auch_dann_da():
    d = bau([({"erledigt": ["Entwurf"], "wartet": ["Mail an Anna senden"], "fertig": True}, erg("grenze", AUFGEHOERT))])
    assert d.lauf("x") == ("fertig", "Es ist alles erledigt, 1 Schritt. Auf Sie wartet noch: Mail an Anna senden.")
    d = bau([({"erledigt": [], "wartet": ["Mail an Anna senden"], "fertig": True}, erg("grenze", AUFGEHOERT))])
    assert d.lauf("x") == ("fertig", "Auf Sie wartet noch: Mail an Anna senden.")  # getan ist nichts: Das behauptet er auch nicht


def test_kam_er_nicht_mehr_zum_nachsehen_sagt_er_auch_das():
    def alles():
        assert d.soll_nachsehen([], ["a", "b", "c"], [])  # so fragt das Werkzeug `stand`, bevor "fertig" gilt
        d.melde(erledigt=["a", "b", "c"])
    d = bau([(alles, erg("grenze", AUFGEHOERT))])
    assert d.lauf("x") == ("fertig", "Getan ist es, aber am Ergebnis nachgesehen habe ich nicht mehr.")


@pytest.mark.parametrize("fertig", [True, False])
def test_arbeitete_er_nach_der_meldung_weiter_folgt_noch_ein_durchgang(fertig):
    """Auch in späteren Durchgängen, und auch, wenn der nächste gar nichts meldet: Alles erledigt ist es erst nach einer Meldung, auf die nichts mehr folgte."""
    n = [0]

    def nachgebessert():
        d.melde(erledigt=["a"], fertig=fertig)
        n[0] += 4
    d = bau([({"offen": ["a"]}, erg("grenze", AUFGEHOERT)), (nachgebessert, erg("grenze", AUFGEHOERT)), (None, erg("grenze", AUFGEHOERT)), ({"erledigt": ["a"], "fertig": True}, erg(text="Jetzt stimmt es."))])
    d.angesetzt = lambda: n[0]
    assert d.lauf("x") == ("fertig", "Jetzt stimmt es.") and len(d.gesehen) == 4 and ["Offen gemeldet ist nichts mehr" in t for t in d.gesehen] == [False, False, True, True]


def test_auch_im_persistent_modus_bleibt_es_liegen_wenn_er_beim_nachbessern_abbrach():
    n = [0]

    def nachgebessert():
        d.melde(erledigt=["a"], fertig=True)
        n[0] += 1
    d = bau([(nachgebessert, erg("fehler", "Das Abo-Kontingent ist gerade aufgebraucht."))])
    d.angesetzt = lambda: n[0]
    assert d.lauf("x", modus=True) == ("fehler", "Das Abo-Kontingent ist gerade aufgebraucht.") and d.pausiert().erledigt == ["a"]


def test_bleibt_etwas_offen_nennt_er_weiter_den_grund():
    d = bau([({"offen": ["b"], "erledigt": ["a"]}, erg("grenze", AUFGEHOERT))] * 9, durchgaenge=2)
    art, satz = d.lauf("x")
    assert art == "grenze" and "Offen ist noch ein Schritt." in satz and "erledigt" not in satz
