"""Still seit dem Kreuz an ihm (weggehen.Stille): Wer ihn mit dem Kreuz wegschickt, will nichts mehr hören, auch keinen Satz dazu, und er hört nur noch auf seinen Namen und die
Sprechtaste. Denken und arbeiten darf er im Rand weiter; was er sonst gesagt hätte, schreibt er kurz hin. Gerufen ist alles wie vorher."""
import threading
import time
from types import SimpleNamespace as N

import pytest

from dirigent import mund, texte
from dirigent.satzstrom import Satzstrom
from dirigent.weggehen import WAS_GESAGT, Stille
from dirigent.weiche import norm
from test_alltag import antwort, blasen, fertig, sagen
from test_alltag import bau as buero  # noqa: F401
from test_bildschirme import d as d_zwei  # noqa: F401
from test_bildschirme import zwei  # noqa: F401
from test_weggehen import d, geklickt, zuletzt  # noqa: F401

LANG = "Die Rechnung vom Oktober ist um 40 Franken höher als sonst. " + " ".join(f"Das ist Punkt {i} der Begründung, und er zählt mit." for i in range(1, 9))


class Stimme(mund.Mund):
    """Der echte Mund ohne Fäden und Lautsprecher: Was er sagt, tönt, bis man ihn still macht."""
    def __init__(self):
        self.an, self.gesagt, self.gestillt, self.spricht, self.toent = True, [], 0, threading.Event(), threading.Event()

    def sage(self, text, zeige=None, stimme=""):
        if self.stumm or not self.an:
            return (zeige or self.bei_stumm)(text.strip())
        self.gesagt.append(text)
        (zeige or (lambda t: None))(text)

    def still(self):
        self.gestillt += 1
        self.spricht.clear()
        self.toent.clear()


@pytest.fixture
def s(d):  # noqa: F811
    d.mund = d.werkzeuge.mund = d.freigabe.mund = Stimme()
    d.strom = Satzstrom(d._claude_sagt)
    d.mund_anschliessen()
    d.k["ohr"]["immer_zuhoeren"] = True
    return d


def gezeigt(d): return [p for p in d.buehne.post if p["art"] == "sage" and p.get("text")]  # noqa: F811
def hoert(d, *saetze): return sagen(d, *saetze, taste=False)  # noqa: F811


def test_mitten_im_satz_ist_er_sofort_still_und_sagt_nichts_dazu(s):
    s.mund.spricht.set()
    s.mund.toent.set()
    geklickt(s)
    assert s.mund.gestillt and not s.mund.spricht.is_set() and s.mund.gesagt == [] and gezeigt(s) == [] and zuletzt(s)["wie"] == "weg"
    s.antwort("Das Fenster ist jetzt zu.")
    assert s.mund.gesagt == [] and [p["text"] for p in gezeigt(s)] == ["Das Fenster ist jetzt zu."] and gezeigt(s)[0]["lesen"]  # geschrieben, einmal


@pytest.mark.parametrize("ruf", ["Name", "Name und Auftrag", "Taste"])
def test_nur_sein_name_und_die_taste_holen_ihn_und_danach_ist_alles_wie_vorher(s, ruf):
    s.k["ohr"]["modus"] = "immer"
    s._rand_pruefen()
    geklickt(s)
    s._rand_pruefen()
    hoert(s, "Räum bitte den Schreibtisch auf", "Ja, mach das", "Öffne Spotify")
    assert s.claude.auftraege == [] and s.apps.auf == [] and gezeigt(s) == [] and s.stille.an and s.ohr.zuhoeren.is_set()  # das Ohr bleibt offen, sonst hörte er seinen Namen nicht
    assert [p["an"] for p in s.buehne.post if p["art"] == "rand"] == [True, False] and s.immer() and not s.hoert_alles()
    sagen(s, {"Name": "Morph", "Name und Auftrag": "Morph, was ist eine Primzahl", "Taste": "Was ist eine Primzahl"}[ruf], taste=ruf == "Taste")
    s._rand_pruefen()
    assert not s.stille.an and not zuletzt(s)["an"] and not s.werkzeuge._klein and s.hoert_alles() and [p["an"] for p in s.buehne.post if p["art"] == "rand"][-1]
    assert (ruf == "Name") == (s.claude.auftraege == []) and (ruf == "Name" or s.mund.gesagt == ["Erledigt."])
    davor = len(s.claude.auftraege)
    hoert(s, "Such mir einen Zug nach Bern")
    assert len(s.claude.auftraege) == davor + 1


def test_kein_nachhoeren_nach_einer_rueckfrage(s):
    s.claude.antworten = [antwort("Nach Art oder nach Datum?")]
    s.claude.warte = threading.Event()
    s.satz("Sortier die Downloads", True)
    geklickt(s)  # während er arbeitet
    s.claude.warte.set()
    fertig(s)
    assert s._wach_bis == 0 and s.figur.zustand() == "idle" and s.mund.gesagt == [] and "Nach Art oder nach Datum?" in blasen(s)
    hoert(s, "Nach Datum")
    assert len(s.claude.auftraege) == 1
    hoert(s, "Morph, nach Datum")
    assert len(s.claude.auftraege) == 2 and not s.stille.an


def test_ein_offenes_angebot_gilt_nicht_mehr(s):
    sagen(s, "Kannst du immer zuhören?")
    assert s.alltag.angebot is not None
    geklickt(s)
    hoert(s, "Ja", "Ja, mach")
    assert s.alltag.angebot is None and not s.immer() and s.stille.an


def test_was_im_rand_fertig_wird_schreibt_er_hin_das_wichtigste_zuerst(s):
    geklickt(s)
    s.antwort("Kurz gesagt.")
    assert gezeigt(s)[-1]["text"] == "Kurz gesagt."
    s.antwort(LANG)
    kurz = gezeigt(s)[-1]["text"]
    assert kurz.startswith("Die Rechnung vom Oktober ist um 40 Franken höher als sonst.") and kurz.endswith("Den Rest sage ich, wenn Sie mich rufen.") and len(kurz) < 260 and s.mund.gesagt == []
    hoert(s, "Morph, was hast du gesagt?")
    assert s.mund.gesagt == [LANG] and s.claude.auftraege == [] and not s.stille.an  # jetzt laut, und ganz
    hoert(s, "Morph, was hast du gesagt?")
    assert len(s.claude.auftraege) == 1  # das weiss danach wieder Claude


def test_mitten_in_einer_antwort_steht_am_schluss_die_ganze_da(s):
    s.strom.beginne(True)
    s.strom.stueck("Erstens ist sie teurer. Zweitens kommt sie später. Drittens fehlt die Beilage. Und")
    assert len(s.mund.gesagt) == 3
    geklickt(s)
    s.strom.stueck(" das war es. Nochmals: Sie ist teurer.")
    s._ende_zeigen("fertig", "Erstens ist sie teurer. Zweitens kommt sie später.")
    assert len(s.mund.gesagt) == 3 and gezeigt(s)[-1]["text"] == "Erstens ist sie teurer. Zweitens kommt sie später."


def test_was_er_nur_nebenbei_zeigt_holt_ihn_nicht_hervor_ein_fehler_schon(s):
    geklickt(s)
    s.blase("Okay.")
    s._zeig_nur("Spotify ist offen.")
    assert gezeigt(s) == []
    s._ende_zeigen("fehler", "Das Fenster ist gesperrt.")
    assert [(p["text"], p.get("rot")) for p in gezeigt(s)] == [("Das Fenster ist gesperrt.", True)] and s.mund.gesagt == []


def test_eine_karte_gilt_wie_immer_und_wird_nur_nicht_vorgelesen(s):
    ergebnis = []
    geklickt(s)
    faden = threading.Thread(target=lambda: ergebnis.append(s.freigabe.frage("Soll ich das abschicken?", "An: Tim", "Hallo")))
    faden.start()
    ende = time.monotonic() + 3
    while not (s.freigabe.offen and [p for p in s.buehne.post if p["art"] == "karte"]) and time.monotonic() < ende:
        time.sleep(0.01)
    time.sleep(0.1)
    assert s.mund.gesagt == [] and gezeigt(s) == [] and s.figur.zustand() == "confirm"
    s.freigabe_post.put(("abschicken", True, 0.0))  # der Knopf, oder zweimal die Taste
    faden.join(5)
    assert ergebnis and ergebnis[0] and s.mund.gesagt == [] and s.stille.an


def test_mitten_in_einer_erklaerung_liest_man_weiter(s):
    """Die Tafel bleibt, sein Satz steht darunter, und jeder Schritt wartet so lange, wie man zum Lesen braucht."""
    w, satz = s.werkzeuge, "Der Bremsweg wächst mit dem Quadrat der Geschwindigkeit."
    s.mund.spricht.set()
    start, dauer = time.monotonic(), []
    faden = threading.Thread(target=lambda: (w._sprich_einmal(satz, 0.0), dauer.append(time.monotonic() - start)))
    faden.start()
    time.sleep(0.2)
    geklickt(s)
    faden.join(10)
    from dirigent.werkzeuge import LESEN_S
    assert dauer and dauer[0] >= len(satz) * LESEN_S - 0.1 and s.mund.gesagt == [satz]
    w._sprich_einmal("Und jetzt doppelt so schnell.", 0.0)
    assert s.mund.gesagt == [satz] and gezeigt(s)[-1]["text"] == "Und jetzt doppelt so schnell."


def test_waehrend_helfer_arbeiten_laufen_sie_weiter(s):
    lief = threading.Event()
    s.arbeit = threading.Thread(target=lief.wait, daemon=True)
    s.arbeit.start()
    geklickt(s)
    assert s.beschaeftigt() and not s.stopp.is_set()
    s._ende_zeigen("fertig", "Alle drei Helfer sind fertig.")
    lief.set()
    assert s.mund.gesagt == [] and gezeigt(s)[-1]["text"] == "Alle drei Helfer sind fertig."


def test_stopp_haelt_ihn_auch_im_rand_an_aber_nur_wenn_er_etwas_tut(s):
    geklickt(s)
    hoert(s, "Stopp")
    assert not s.stopp.is_set() and gezeigt(s) == []
    s.claude.warte = threading.Event()
    s._wieder_laut()
    s.satz("Sortier die Downloads", True)
    geklickt(s)
    s.satz("Stopp", False)
    assert s.stopp.is_set() and s.stille.an and s.mund.gesagt == [] and gezeigt(s)[-1]["text"] == "Gestoppt"
    s.claude.warte.set()
    fertig(s)


def test_zweimal_schnell_geklickt_ist_einmal(s):
    geklickt(s)
    ort = s.werkzeuge._fort
    geklickt(s)
    assert s.werkzeuge._fort == ort and s.stille.an and zuletzt(s)["wie"] == "weg"
    hoert(s, "Morph")
    assert not s.stille.an and not zuletzt(s)["an"]


def test_der_name_gleich_nach_dem_klick_gewinnt(s):
    for _ in range(25):
        faden = threading.Thread(target=geklickt, args=(s,))
        faden.start()
        ende = time.monotonic() + 2
        while not s.stille.an and time.monotonic() < ende:
            pass
        s.satz("Morph", False)
        faden.join(5)
        assert not s.stille.an and not zuletzt(s)["an"] and not s.werkzeuge._klein


def test_was_er_vor_dem_klick_noch_sagte_tut_er_still(s):
    """Er sagt etwas, klickt aufs Kreuz, und erst dann ist der Satz erkannt: Der Klick kam später, also bleibt er still."""
    s.ohr.begonnen = {7: time.monotonic() - 2}
    s._satz_nr = 7
    geklickt(s)
    s._satz("Morph, was ist eine Primzahl", False)
    fertig(s)
    assert len(s.claude.auftraege) == 1 and s.stille.an and s.mund.gesagt == [] and "Erledigt." in blasen(s)
    s._satz("Morph", False)
    assert s.stille.an


def test_vorgemerktes_kommt_dran_und_weckt_ihn_nicht(s):
    s.claude.warte = threading.Event()
    s.satz("Sortier die Downloads", True)
    s.satz("Morph, und danach such einen Zug nach Bern", False)
    geklickt(s)
    s.claude.warte.set()
    fertig(s)
    assert len(s.claude.auftraege) == 2 and s.stille.an and s.mund.gesagt == []


def test_an_der_kuppe_geklickt_oder_herausgezogen_ist_gerufen(s, monkeypatch, tmp_path):
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    geklickt(s)
    s.bedienung._hervor({})
    assert not s.stille.an
    geklickt(s)
    s.bedienung._platz({"wo": [.5, .5]})
    assert not s.stille.an and not zuletzt(s)["an"]


def test_gesprochen_geh_weg_und_die_anderen_kreuze_lassen_ihn_reden(s):
    sagen(s, "Geh weg")
    assert zuletzt(s)["wie"] == "weg" and not s.stille.an
    s.antwort("Fertig sortiert.")
    assert s.mund.gesagt == ["Fertig sortiert."]
    s.bedienung._tafel({"nrn": ["f1"]})
    s.bedienung._blase({})
    assert not s.stille.an


def test_gemerkt_ist_nichts():
    """Ein neuer Start beginnt nie still."""
    assert not Stille().an
    uhr = [0.0]
    m = Stille(lambda: uhr[0])
    m.hauptsache(LANG)
    uhr[0] = m.FRISCH_S + 1
    assert m.nimm() == ""


def test_ein_einziger_endloser_satz_wird_gekuerzt():
    kurz = Stille().hauptsache("und dann " * 60)
    assert "…" in kurz and len(kurz) < 260
    texte.setze("en")
    try:
        assert Stille().hauptsache(LANG).endswith("Call me and I'll tell you the rest.")
    finally:
        texte.setze("de")


@pytest.mark.parametrize("satz", ["Was hast du gesagt?", "Was hast du eben geschrieben?", "Und der Rest?", "Sag mir den Rest", "What did you say?", "What was that?", "Tell me the rest"])
def test_so_fragt_man_nach(satz):
    assert WAS_GESAGT.match(norm(satz))


@pytest.mark.parametrize("satz", ["Was hast du gesagt, als Tim fragte?", "Was war das für ein Film?", "Räum den Rest auf", "Was hast du gelöscht?"])
def test_das_fragt_etwas_anderes(satz):
    assert not WAS_GESAGT.match(norm(satz))
