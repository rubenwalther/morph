"""Verhörte Befehle: erkannt wird, was klar nach einem festen Befehl klingt, alles andere geht unverändert an Claude."""
import pytest
from test_alltag import QUELLE, bau, fertig, sagen  # noqa: F401

from morph.audio import misheard
from morph.language import understanding
from morph.language.understanding import understand


@pytest.mark.parametrize(("gehoert", "gemeint"), [
    ("Video Modus ran", "Videomodus an"), ("Stopp Uhr ran", "Stoppuhr an"), ("Tafel unten rächts", "Tafel unten rechts"), ("Denk mähr nach", "Denk mehr nach"), ("Hör immer tu", "Hör immer zu"),
    ("Persistent Moduls an", "Persistent-Modus an"), ("Nimm Oppus", "Nimm Opus"), ("Think mohr", "Think more"), ("Voice of", "Voice off"), ("Board bottom ride", "Board bottom right")])
def test_verhoerte_befehle(gehoert, gemeint):
    assert understand(gehoert).kind == "frei" and misheard.meant(gehoert)[0] == gemeint


@pytest.mark.parametrize("satz", ["Schlaf gut", "Video anhalten", "Stell die Uhr", "Denk daran", "Nimm Obst", "Use Excel", "Go to sheets", "Tafel Schokolade", "Welches Mikroskop", "Nachtmodus an", "Dark mode on", "Ton aus",
                                  "Was kostet das", "Auf Englisch übersetzen", "Show my photos", "Hör ihm zu", "Lies das", "Ja", "Seite 14", "Kannst du mir bitte noch den Videomodus in Zoom genauer erklären",
                                  "Stumm an", "Stumm aus", "Switch to the app", "What did they cost?", "Was hätte das gekostet?", "Make the bird smaller", "Delete my quotes"])
def test_gewoehnliche_saetze_bleiben_auftraege(satz):
    assert misheard.meant(satz) is None


def test_loeschen_schlaegt_er_nie_selbst_vor():
    assert not any(art == "zettel" and teile[0] == "weg" for art, teile in misheard.sentences().values())
    assert misheard.meant("Merkzettel lesen")[0] == "Merkzettel zeigen"


def test_kein_satz_aus_der_sammlung_wird_umgedeutet():
    zeilen = [z.split("\t") for z in (QUELLE / "tests/saetze.tsv").read_text(encoding="utf-8").splitlines() if z and not z.startswith("#")]
    frei = [z[0] for z in zeilen if len(z) > 1 and z[1] == "frei"]
    assert len(frei) > 200 and [s for s in frei if misheard.meant(s)] == []


def test_was_mehr_freigibt_fragt_er_immer_zuerst():
    for satz, (art, _) in misheard.sentences().items():
        treffer = misheard.meant(satz)
        assert treffer is None or treffer[0] == satz or misheard.sentences()[treffer[0]][0] == art
        if art in ("ohr", "persistent", "zahlwoerter", "konto", "beenden", "modell", "weg"):
            assert art not in misheard.HARMLESS


def test_eindeutig_und_harmlos_geht_sofort_sonst_fragt_er(bau):  # noqa: F811
    d = bau()
    sagen(d, "Tafel unten rächts")
    assert not d.claude.auftraege and d.tools.board_place
    sagen(d, "Hör immer tu")
    assert "Hör immer zu" in d.voice.said[-1] and not d.claude.auftraege and not d.always_listens()
    sagen(d, "Ja")
    assert d.always_listens() and not d.claude.auftraege


def test_wiederholt_er_den_satz_bekommt_ihn_claude(bau):  # noqa: F811
    d = bau()
    sagen(d, "Hör immer tu", "Hör immer tu")
    assert d.claude.auftraege == ["Hör immer tu"] and not d.always_listens()


def test_zweimal_kleiner_heisst_zweimal(bau):  # noqa: F811
    d = bau()
    sagen(d, "Denk mähr nach", "Denk mähr nach")
    assert d.thinking_depth.current() == "high" and d.config["gehirn"]["gruendlichkeit"] == "low" and not d.claude.auftraege


def test_nach_einem_ja_oder_einer_minute_fragt_er_wieder(bau):  # noqa: F811
    d = bau()
    sagen(d, "Hör immer tu", "Ja", "Nur noch auf das Weckwort", "Hör immer tu")
    assert "Meinten Sie" in d.voice.said[-1] and not d.claude.auftraege and not d.always_listens()
    d.everyday._literal = (d.everyday._literal[0], d.everyday._literal[1] - 100)
    d.everyday.offer = None
    sagen(d, "Hör immer tu")
    assert "Meinten Sie" in d.voice.said[-1] and not d.claude.auftraege


@pytest.mark.parametrize("satz", ["Hör immer tu", "Persistent Moduls an"])
def test_was_ihm_mehr_erlaubt_geht_auch_nach_der_frage_nur_mit_taste(bau, satz):  # noqa: F811
    d = bau()
    vorher = str(d.config.values)
    sagen(d, f"Morph, {satz}", "Morph, ja", "Ja, mach", taste=False)
    assert str(d.config.values) == vorher and not d.always_listens() and d.voice.is_on


@pytest.mark.parametrize("ja", ["Ja genau, das meinte ich", "Genau", "Ja", "Richtig, das habe ich gemeint", "Yes, that's what I meant", "Exactly", "Ja, das war's", "Das habe ich gemeint", "Das meinte ich"])
def test_ja_genau_das_meinte_ich_ohne_taste(bau, ja):  # noqa: F811
    d = bau()
    sagen(d, "Morph, denk mähr nach", taste=False)
    assert d.voice.said[-1] == "Meinten Sie «Denk mehr nach»?" and d.config["gehirn"]["gruendlichkeit"] == "low"
    d.everyday.voice_done()
    sagen(d, ja, taste=False)
    assert d.thinking_depth.current() == "medium" and not d.claude.auftraege


def test_nein_heisst_woertlich_gemeint(bau):  # noqa: F811
    d = bau()
    sagen(d, "Morph, denk mähr nach", taste=False)
    d.everyday.voice_done()
    sagen(d, "Nein", taste=False)
    assert [a.lower() for a in d.claude.auftraege] == ["denk mähr nach"] and d.config["gehirn"]["gruendlichkeit"] == "low"


@pytest.mark.parametrize("satz", ["Ja, aber zuerst die Mail", "Genau das Bild meinte ich nicht", "Ist das genau?", "Das meinte er auch", "Genau hier klicken", "Richtig gut", "Das habe ich", "Das war's", "So war es"])
def test_kein_ja(satz):
    assert not understanding.is_yes_to_offer(satz)


@pytest.mark.parametrize("satz", ["Was hat die gekostet?", "Was hat der gekostet?", "Was hat dies gekostet?", "Make the part smaller", "Make the word smaller", "Make the beard smaller"])
def test_ein_anderes_ding_ist_kein_verhoerter_befehl(satz):
    """War ein Fehler: "Was hat die gekostet?" (eine Jacke) nannte seine eigenen Kosten, "Make the part smaller" verkleinerte sofort die Tafel."""
    assert understand(satz).kind == "frei" and misheard.meant(satz) is None


def gefragt(d, satz="Morph, nimm Opus"):
    sagen(d, satz, taste=False)
    d.everyday.voice_done()
    return d


def opus(d): return "opus" in d.config["gehirn"]["modell"]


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
    assert not opus(d) and "Soll ich das tun?" in "".join(p.get("text", "") for p in d.stage.post if p["art"] == "sage")
    assert opus(sagen(d, "Ja, das meinte ich", taste=False))


def test_nein_ich_meinte_aus_dem_zimmer_wird_kein_auftrag(bau):  # noqa: F811
    """War ein Fehler: Im Modus "immer" machte ein "Nein, ich meinte ..." bis zu einer Minute nach seiner Frage einen Auftrag daraus."""
    d = gefragt(bau("immer"))
    d.everyday.question_until = d._awake_until = 0.0
    d.everyday._only_yes = False
    sagen(d, "Nein", taste=False)
    assert d.everyday.offer is None and not d.claude.auftraege and not opus(d)
    d = sagen(gefragt(bau()), "Hast du das Brot gekauft?", "Nein, ich meinte die Milch", taste=False)
    assert not d.claude.auftraege and d.everyday.offer is not None


@pytest.mark.parametrize("satz, auftrag", [("Nein, ich meinte die Seite vierzehn", "die Seite vierzehn"), ("Ich meinte die Seite vierzehn", "die Seite vierzehn"), ("Denk mähr nach", "denk mähr nach")])
def test_gleich_nach_der_frage_berichtigen(bau, satz, auftrag):  # noqa: F811
    d = sagen(gefragt(bau(), "Morph, denk mähr nach"), satz, taste=False)
    assert [a.lower() for a in d.claude.auftraege] == [auftrag.lower()] and d.config["gehirn"]["gruendlichkeit"] == "low"


def test_nein_waehrend_er_arbeitet_wird_vorgemerkt(bau):  # noqa: F811
    """War ein Fehler: Das wörtlich Gemeinte ging an der Prüfung "läuft schon etwas" vorbei."""
    import threading
    d = gefragt(bau(), "Morph, denk mähr nach")
    d.claude.warte = threading.Event()
    d.run_task("Lies die Seite")
    d.take_sentence("Nein", True)
    assert len(d.everyday.noted) == 1
    d.claude.warte.set()
    fertig(d)
    assert [a.lower() for a in d.claude.auftraege] == ["lies die seite", "denk mähr nach"]


@pytest.mark.parametrize("satz", ["Vergiss es", "Sei still", "Schlaf"])
def test_auf_seine_frage_darf_man_auch_abwinken(bau, satz):  # noqa: F811
    """War ein Fehler: Zwölf Sekunden lang hörte er nur auf Ja und Nein, auch "Sei still" verschwand wortlos."""
    d = sagen(gefragt(bau()), satz, taste=False)
    assert d.everyday.offer is None and not d.claude.auftraege and d.figure.asleep == (satz == "Schlaf")


def test_was_die_taste_braucht_oeffnet_kein_ohr(bau):  # noqa: F811
    d = sagen(bau(), "Morph, hör immer tu", taste=False)
    d.everyday.voice_done()
    assert d.everyday.offer[3] == "immer" and d.everyday.question_until == 0.0


def test_nein_gehoert_ihm_und_nie_dem_chat(bau):  # noqa: F811
    d = bau()
    assert not d.everyday.is_for_offer("Nein") and not d.everyday.is_for_offer("Nein, ich meinte die Milch")
    gefragt(d).everyday.question_until = 0.0
    assert d.everyday.is_for_offer("Nein") and d.everyday.is_for_offer("Nein, ich meinte die Milch") and not d.everyday.is_for_offer("Und jetzt die Tests")


def test_vorgemerktes_geht_nie_verloren_und_erbt_kein_ja(bau):  # noqa: F811
    """Helfer und Chats merken aus eigenen Fäden vor, genau während ein bejahter Satz läuft oder die Liste geleert wird."""
    d = bau()
    a, d.everyday._thread = d.everyday, object()  # der Faden läuft hier nicht
    a.approved = True
    assert a.note_for_later("Nimm den anderen", True) and a.noted[0][4] is False
    a._lock.acquire()
    try:
        import threading
        f = threading.Thread(target=a.stopped, daemon=True)
        f.start()
        f.join(0.2)
        assert f.is_alive() and a.noted  # wartet auf die Sperre
    finally:
        a._lock.release()
    f.join(2)
    assert a.noted == []
