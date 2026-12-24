"""Verhörte Befehle: erkannt wird, was klar nach einem festen Befehl klingt, alles andere geht unverändert an Claude."""
import pytest
from test_alltag import QUELLE, bau, fertig, sagen  # noqa: F401

from dirigent import verhoert, weiche
from dirigent.weiche import verstehe


@pytest.mark.parametrize(("gehoert", "gemeint"), [
    ("Video Modus ran", "Videomodus an"), ("Stopp Uhr ran", "Stoppuhr an"), ("Tafel unten rächts", "Tafel unten rechts"), ("Denk mähr nach", "Denk mehr nach"), ("Hör immer tu", "Hör immer zu"),
    ("Persistent Moduls an", "Persistent-Modus an"), ("Nimm Oppus", "Nimm Opus"), ("Think mohr", "Think more"), ("Voice of", "Voice off"), ("Board bottom ride", "Board bottom right")])
def test_verhoerte_befehle(gehoert, gemeint):
    assert verstehe(gehoert).art == "frei" and verhoert.meinte(gehoert)[0] == gemeint


@pytest.mark.parametrize("satz", ["Schlaf gut", "Video anhalten", "Stell die Uhr", "Denk daran", "Nimm Obst", "Use Excel", "Go to sheets", "Tafel Schokolade", "Welches Mikroskop", "Nachtmodus an", "Dark mode on", "Ton aus",
                                  "Was kostet das", "Auf Englisch übersetzen", "Show my photos", "Hör ihm zu", "Lies das", "Ja", "Seite 14", "Kannst du mir bitte noch den Videomodus in Zoom genauer erklären",
                                  "Stumm an", "Stumm aus", "Switch to the app", "What did they cost?", "Was hätte das gekostet?", "Make the bird smaller", "Delete my quotes"])
def test_gewoehnliche_saetze_bleiben_auftraege(satz):
    assert verhoert.meinte(satz) is None


def test_loeschen_schlaegt_er_nie_selbst_vor():
    assert not any(art == "zettel" and teile[0] == "weg" for art, teile in verhoert.saetze().values())
    assert verhoert.meinte("Merkzettel lesen")[0] == "Merkzettel zeigen"


def test_kein_satz_aus_der_sammlung_wird_umgedeutet():
    zeilen = [z.split("\t") for z in (QUELLE / "tests/saetze.tsv").read_text(encoding="utf-8").splitlines() if z and not z.startswith("#")]
    frei = [z[0] for z in zeilen if len(z) > 1 and z[1] == "frei"]
    assert len(frei) > 200 and [s for s in frei if verhoert.meinte(s)] == []


def test_was_mehr_freigibt_fragt_er_immer_zuerst():
    for satz, (art, _) in verhoert.saetze().items():
        treffer = verhoert.meinte(satz)
        assert treffer is None or treffer[0] == satz or verhoert.saetze()[treffer[0]][0] == art
        if art in ("ohr", "persistent", "zahlwoerter", "konto", "beenden", "modell", "weg"):
            assert art not in verhoert.HARMLOS


def test_eindeutig_und_harmlos_geht_sofort_sonst_fragt_er(bau):  # noqa: F811
    d = bau()
    sagen(d, "Tafel unten rächts")
    assert not d.claude.auftraege and d.werkzeuge.tafel_wo
    sagen(d, "Hör immer tu")
    assert "Hör immer zu" in d.mund.gesagt[-1] and not d.claude.auftraege and not d.immer()
    sagen(d, "Ja")
    assert d.immer() and not d.claude.auftraege


def test_wiederholt_er_den_satz_bekommt_ihn_claude(bau):  # noqa: F811
    d = bau()
    sagen(d, "Hör immer tu", "Hör immer tu")
    assert d.claude.auftraege == ["Hör immer tu"] and not d.immer()


def test_zweimal_kleiner_heisst_zweimal(bau):  # noqa: F811
    d = bau()
    sagen(d, "Denk mähr nach", "Denk mähr nach")
    assert d.denktiefe.gilt() == "high" and d.k["gehirn"]["gruendlichkeit"] == "low" and not d.claude.auftraege


def test_nach_einem_ja_oder_einer_minute_fragt_er_wieder(bau):  # noqa: F811
    d = bau()
    sagen(d, "Hör immer tu", "Ja", "Nur noch auf das Weckwort", "Hör immer tu")
    assert "Meinten Sie" in d.mund.gesagt[-1] and not d.claude.auftraege and not d.immer()
    d.alltag._woertlich = (d.alltag._woertlich[0], d.alltag._woertlich[1] - 100)
    d.alltag.angebot = None
    sagen(d, "Hör immer tu")
    assert "Meinten Sie" in d.mund.gesagt[-1] and not d.claude.auftraege


@pytest.mark.parametrize("satz", ["Hör immer tu", "Persistent Moduls an"])
def test_was_ihm_mehr_erlaubt_geht_auch_nach_der_frage_nur_mit_taste(bau, satz):  # noqa: F811
    d = bau()
    vorher = str(d.k.werte)
    sagen(d, f"Morph, {satz}", "Morph, ja", "Ja, mach", taste=False)
    assert str(d.k.werte) == vorher and not d.immer() and d.mund.an


@pytest.mark.parametrize("ja", ["Ja genau, das meinte ich", "Genau", "Ja", "Richtig, das habe ich gemeint", "Yes, that's what I meant", "Exactly", "Ja, das war's", "Das habe ich gemeint", "Das meinte ich"])
def test_ja_genau_das_meinte_ich_ohne_taste(bau, ja):  # noqa: F811
    d = bau()
    sagen(d, "Morph, denk mähr nach", taste=False)
    assert d.mund.gesagt[-1] == "Meinten Sie «Denk mehr nach»?" and d.k["gehirn"]["gruendlichkeit"] == "low"
    d.alltag.stimme_fertig()
    sagen(d, ja, taste=False)
    assert d.denktiefe.gilt() == "medium" and not d.claude.auftraege


def test_nein_heisst_woertlich_gemeint(bau):  # noqa: F811
    d = bau()
    sagen(d, "Morph, denk mähr nach", taste=False)
    d.alltag.stimme_fertig()
    sagen(d, "Nein", taste=False)
    assert [a.lower() for a in d.claude.auftraege] == ["denk mähr nach"] and d.k["gehirn"]["gruendlichkeit"] == "low"


@pytest.mark.parametrize("satz", ["Ja, aber zuerst die Mail", "Genau das Bild meinte ich nicht", "Ist das genau?", "Das meinte er auch", "Genau hier klicken", "Richtig gut", "Das habe ich", "Das war's", "So war es"])
def test_kein_ja(satz):
    assert not weiche.ja_zum_angebot(satz)


@pytest.mark.parametrize("satz", ["Was hat die gekostet?", "Was hat der gekostet?", "Was hat dies gekostet?", "Make the part smaller", "Make the word smaller", "Make the beard smaller"])
def test_ein_anderes_ding_ist_kein_verhoerter_befehl(satz):
    """War ein Fehler: "Was hat die gekostet?" (eine Jacke) nannte seine eigenen Kosten, "Make the part smaller" verkleinerte sofort die Tafel."""
    assert verstehe(satz).art == "frei" and verhoert.meinte(satz) is None


def gefragt(d, satz="Morph, nimm Opus"):
    sagen(d, satz, taste=False)
    d.alltag.stimme_fertig()
    return d


def opus(d): return "opus" in d.k["gehirn"]["modell"]


@pytest.mark.parametrize("satz", ["Okay", "Right", "Sure", "Yeah", "Stimmt", "Richtig", "Correct", "That's it", "Ja gut", "Passt"])
@pytest.mark.parametrize("modus", ["morph", "immer"])
def test_was_ein_video_so_sagt_ist_ohne_taste_kein_ja(bau, satz, modus):  # noqa: F811
    d = gefragt(bau(modus))
    sagen(d, satz, taste=False)
    assert not opus(d) and not d.claude.auftraege
    sagen(d, "Ja", taste=False)  # die Frage steht noch
    assert opus(d)


@pytest.mark.parametrize("satz", ["Okay", "Stimmt", "Ja gut", "That's it"])
def test_mit_taste_oder_weckwort_gilt_jedes_ja(bau, satz):  # noqa: F811
    assert opus(sagen(gefragt(bau()), satz)) and opus(sagen(gefragt(bau()), f"Morph, {satz}", taste=False))


def test_im_gespraech_genuegt_ein_blosses_ja_nicht(bau):  # noqa: F811
    d = sagen(gefragt(bau()), "Hast du das Brot gekauft?", "Ja", taste=False)
    assert not opus(d) and "Soll ich das tun?" in "".join(p.get("text", "") for p in d.buehne.post if p["art"] == "sage")
    assert opus(sagen(d, "Ja, das meinte ich", taste=False))


def test_nein_ich_meinte_aus_dem_zimmer_wird_kein_auftrag(bau):  # noqa: F811
    """War ein Fehler: Im Modus "immer" machte ein "Nein, ich meinte ..." bis zu einer Minute nach seiner Frage einen Auftrag daraus."""
    d = gefragt(bau("immer"))
    d.alltag.frage_bis = d._wach_bis = 0.0
    d.alltag._nur_ja = False
    sagen(d, "Nein", taste=False)
    assert d.alltag.angebot is None and not d.claude.auftraege and not opus(d)
    d = sagen(gefragt(bau()), "Hast du das Brot gekauft?", "Nein, ich meinte die Milch", taste=False)
    assert not d.claude.auftraege and d.alltag.angebot is not None


@pytest.mark.parametrize("satz, auftrag", [("Nein, ich meinte die Seite vierzehn", "die Seite vierzehn"), ("Ich meinte die Seite vierzehn", "die Seite vierzehn"), ("Denk mähr nach", "denk mähr nach")])
def test_gleich_nach_der_frage_berichtigen(bau, satz, auftrag):  # noqa: F811
    d = sagen(gefragt(bau(), "Morph, denk mähr nach"), satz, taste=False)
    assert [a.lower() for a in d.claude.auftraege] == [auftrag.lower()] and d.k["gehirn"]["gruendlichkeit"] == "low"


def test_nein_waehrend_er_arbeitet_wird_vorgemerkt(bau):  # noqa: F811
    """War ein Fehler: Das wörtlich Gemeinte ging an der Prüfung "läuft schon etwas" vorbei."""
    import threading
    d = gefragt(bau(), "Morph, denk mähr nach")
    d.claude.warte = threading.Event()
    d.auftrag("Lies die Seite")
    d.satz("Nein", True)
    assert len(d.alltag.vorgemerkt) == 1
    d.claude.warte.set()
    fertig(d)
    assert [a.lower() for a in d.claude.auftraege] == ["lies die seite", "denk mähr nach"]


@pytest.mark.parametrize("satz", ["Vergiss es", "Sei still", "Schlaf"])
def test_auf_seine_frage_darf_man_auch_abwinken(bau, satz):  # noqa: F811
    """War ein Fehler: Zwölf Sekunden lang hörte er nur auf Ja und Nein, auch "Sei still" verschwand wortlos."""
    d = sagen(gefragt(bau()), satz, taste=False)
    assert d.alltag.angebot is None and not d.claude.auftraege and d.figur.schlaeft == (satz == "Schlaf")


def test_was_die_taste_braucht_oeffnet_kein_ohr(bau):  # noqa: F811
    d = sagen(bau(), "Morph, hör immer tu", taste=False)
    d.alltag.stimme_fertig()
    assert d.alltag.angebot[3] == "immer" and d.alltag.frage_bis == 0.0


def test_nein_gehoert_ihm_und_nie_dem_chat(bau):  # noqa: F811
    d = bau()
    assert not d.alltag.meint_angebot("Nein") and not d.alltag.meint_angebot("Nein, ich meinte die Milch")
    gefragt(d).alltag.frage_bis = 0.0
    assert d.alltag.meint_angebot("Nein") and d.alltag.meint_angebot("Nein, ich meinte die Milch") and not d.alltag.meint_angebot("Und jetzt die Tests")


def test_vorgemerktes_geht_nie_verloren_und_erbt_kein_ja(bau):  # noqa: F811
    """Helfer und Chats merken aus eigenen Fäden vor, genau während ein bejahter Satz läuft oder die Liste geleert wird."""
    d = bau()
    a, d.alltag._faden = d.alltag, object()  # der Faden läuft hier nicht
    a.bejaht = True
    assert a.vormerken("Nimm den anderen", True) and a.vorgemerkt[0][4] is False
    a._sperre.acquire()
    try:
        import threading
        f = threading.Thread(target=a.gestoppt, daemon=True)
        f.start()
        f.join(0.2)
        assert f.is_alive() and a.vorgemerkt  # wartet auf die Sperre
    finally:
        a._sperre.release()
    f.join(2)
    assert a.vorgemerkt == []
