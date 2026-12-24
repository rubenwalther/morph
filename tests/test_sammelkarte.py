"""Eine Karte und ein Ja für alles, was zusammengehört (dirigent/sammelkarte.py). Davor hiess "Ja, ausser die PDFs" Nein: Die Karte ging zu, und Claude fing von vorn an."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dirigent import texte  # noqa: E402
from dirigent.sammelkarte import KLICK, NAMEN_MAX, Posten, Sammlung  # noqa: E402


@pytest.fixture(autouse=True)
def deutsch():
    texte.setze("de")
    yield
    texte.setze("de")


NAMEN = {"Alte Screenshots": ["Screenshot 2026-10-01.png", "Screenshot 2026-10-02.png", "Bildschirmfoto 3.png"], "Installer": ["setup_obs.exe", "zoom.msi", "Rechner-Setup.exe"],
         "Doppelte": ["Rechnung Swisscom (1).pdf", "Skript (2).pdf", "Hund am See (1).jpg"]}


def karte(namen=NAMEN): return Sammlung("papierkorb", tuple(Posten(n, g, 1000) for g, ns in namen.items() for n in ns))
def weg(s, satz):
    wie, rest = s.nimm_aus(satz)
    assert set(rest.posten) <= set(s.posten)  # nie mehr
    return wie, sorted({p.name for p in s.posten} - {p.name for p in rest.posten})


PDFS, SHOTS, EXE = ["Rechnung Swisscom (1).pdf", "Skript (2).pdf"], sorted(NAMEN["Alte Screenshots"]), sorted(NAMEN["Installer"])


@pytest.mark.parametrize("satz, fehlt", [
    ("Ja, ausser die PDFs", PDFS), ("Ja, außer die PDFs.", PDFS), ("Alle ausser den Screenshots", SHOTS), ("Lass die Rechnung drin", PDFS[:1]), ("Yes, but keep the PDFs", PDFS), ("Ja, bis auf die Installer", EXE),
    ("Ja, aber ohne die Rechnung", PDFS[:1]), ("Ja, aber nicht die PDFs", PDFS), ("Ja, aber die PDFs nicht", PDFS), ("Ja, die PDFs nicht", PDFS), ("Behalt die PDFs", PDFS), ("Everything except the installers", EXE),
    ("Yes, except the PDFs and the screenshots", sorted(PDFS + SHOTS)), ("Ja, ausser die PDFs und die Installer", sorted(PDFS + EXE)), ("Ja, ausser die PDFs, die brauche ich noch", PDFS), ("Lösch alles ausser den PDF's", PDFS),
    ("Ja, aber lass die Rechnung von Swisscom drin", PDFS[:1]), ("Delete all but not the screenshots", SHOTS), ("Yes, but leave the invoice Swisscom", None), ("Ja, nur die Installer", sorted(PDFS + SHOTS + ["Hund am See (1).jpg"])),
    ("Ja, ausser dem Hund", ["Hund am See (1).jpg"]), ("Ja zu allem ausser den Screenshots", SHOTS), ("Ja, nimm die PDFs raus", PDFS), ("Ja, ausser die alten Screenshots", SHOTS), ("Yes, without the PDFs", PDFS),
    ("Okay, lass aber bitte die Rechnung drin.", PDFS[:1]), ("Ja mach, aber ohne die Installer", EXE), ("Mach das, ausser bei den PDFs", None), ("Ja, aber die Screenshots behalte ich", SHOTS), ("Okay, but skip the PDFs", PDFS), ("Ja, aber die Rechnung behalten", PDFS[:1]), ("Ja, aber die Rechnung nicht löschen", PDFS[:1])])
def test_klar_gesagt_geht_es_gleich_los(satz, fehlt):
    wie, heraus = weg(karte(), satz)
    if fehlt is None:  # ein Wort, das er nicht kennt: lieber nochmals fragen
        assert wie == "nochmal"
    else:
        assert (wie, heraus) == ("los", fehlt)


@pytest.mark.parametrize("satz, fehlt", [
    ("Ja, ausser die PDFs?", PDFS), ("Nein, die PDFs nicht", PDFS), ("Nein, lass die PDFs drin", PDFS), ("Die PDFs nicht", PDFS), ("Nicht die PDFs", PDFS), ("Ja, ausser die PDFs von letzter Woche", PDFS), ("Ja, ausser die Verträge", []),
    ("Ja, ausser den letzten drei", []), ("Ja, ausser die alten", []), ("Ja, ausser die PDFs und schreib Lea", PDFS), ("Ja, ausser das Setup", EXE), ("Die Rechnung brauche ich noch", PDFS[:1]), ("Ja, ausser die Rechnug", PDFS[:1]),
    ("Alle ausser den Screenshots, den Installern und den Doppelten", []), ("Warte, das sind viele, lass die PDFs drin", PDFS), ("Nur die Installer", sorted(PDFS + SHOTS + ["Hund am See (1).jpg"]))])
def test_unklar_wird_die_karte_hoechstens_kleiner_und_fragt_nochmals(satz, fehlt):
    assert weg(karte(), satz) == ("nochmal", fehlt)


def test_mehrere_zu_einem_wort_in_der_einzahl_sind_nicht_klar():
    s = karte({"Alt": ["Rechnung Mai.pdf", "Rechnung Juni.pdf", "Foto.jpg"]})
    assert weg(s, "Lass die Rechnung drin") == ("nochmal", ["Rechnung Juni.pdf", "Rechnung Mai.pdf"])
    assert weg(s, "Lass die Rechnungen drin") == ("los", ["Rechnung Juni.pdf", "Rechnung Mai.pdf"])
    assert weg(s, "Lass die Rechnung vom Mai drin") == ("los", ["Rechnung Mai.pdf"])


@pytest.mark.parametrize("satz", ["Ja", "Nein", "Mach", "Lass das", "Lass es", "Lass mal", "Mach das ohne zu fragen", "Ja, ohne mich zu fragen", "Nein, ich will das nicht", "Ja zu allem, nur nichts löschen", "Das machst du nicht", "Ich weiss nicht",
                                  "Schick es ab", "Ja, mach den Scheiss, hör auf mich zu fragen", "Warte", "Halt", "", "Wie viele sind das?", "Komm hierher", "Gestern war ich noch im Kino"])
def test_das_nimmt_nichts_heraus(satz):
    assert karte().nimm_aus(satz) is None


@pytest.mark.parametrize("satz", ["Lass alle drin", "Keep them", "Behalt alles", "Lass sie liegen", "Leave them all"])
def test_alles_behalten_heisst_nein(satz):
    assert karte().nimm_aus(satz)[0] == "nein"


@pytest.mark.parametrize("satz", ["lösch alles und " * 18 + "lass die pdfs drin", "mach das es " * 24 + "x ausser y", "ja mach " * 36 + "nicht", "die pdfs nicht " * 19, "ja, " * 74])
def test_ein_langer_satz_haelt_nichts_auf(satz):
    """Der erste Entwurf brauchte für einen davon 25 Sekunden."""
    import time
    t = time.perf_counter()
    karte().nimm_aus(satz)
    assert time.perf_counter() - t < 0.5


def test_nachrichten_nach_dem_empfaenger_nicht_nach_dem_text():
    s = Sammlung("nachrichten", (Posten("Lea Muster", text="Tom kommt später"), Posten("Tom", text="Ich komme später"), Posten("Mia", text="Ich komme später")))
    assert weg(s, "Ja, ausser Tom") == ("los", ["Tom"]) and weg(s, "Yes, but not to Lea") == ("los", ["Lea Muster"]) and weg(s, "Ja, ausser Paul") == ("nochmal", [])


@pytest.mark.parametrize("zahl", [3, 34, 400])
def test_die_karte_nennt_jede_datei_und_der_text_so_viele_wie_platz_haben(zahl):
    s = Sammlung("papierkorb", tuple(Posten(f"Datei {i}.png", ("Alte Screenshots", "Installer", "Doppelte")[i % 3], 2_000_000) for i in range(zahl)))
    d = s.daten()
    assert s.aktion() == f"{zahl} Dateien in den Papierkorb" and texte.kartensatz(s.aktion()) == f"{zahl} Dateien in den Papierkorb?"
    assert [g["name"] for g in d["gruppen"]] == ["alte Screenshots", "Installer", "Doppelte"] and len({e["id"] for g in d["gruppen"] for e in g["eintraege"]}) == zahl
    text = s.inhalt()
    assert text.count(".png") == min(zahl, NAMEN_MAX) and ("weitere" in text) == (zahl > NAMEN_MAX) and all(g in text for g in ("Alte Screenshots", "Installer", "Doppelte"))
    assert Sammlung("papierkorb", s.posten[:1]).aktion() == "1 Datei in den Papierkorb"


def test_was_er_herausnahm_bleibt_auf_der_karte_zu_sehen_und_die_nummern_bleiben():
    s = karte()
    r = s.nimm_aus("Ja, ausser die PDFs")[1]
    assert r.id == s.id and [g["eintraege"] for g in r.daten()["gruppen"]] == [g["eintraege"] for g in s.daten()["gruppen"]] and len(r.daten()["heraus"]) == 2 and sorted(r.nrn()) == [0, 1, 2, 3, 4, 5, 8]
    assert karte().id != s.id


def test_ein_klick_nimmt_heraus_und_wieder_hinein_nie_etwas_neues():
    s = karte()
    alle = s.posten
    assert s.klick(KLICK + "3") and 3 not in s.nrn() and s.klick(KLICK + "3") and s.posten == alle and s.klick(KLICK + "77") and s.posten == alle and not s.klick("3") and not s.klick("Ja")


@pytest.mark.parametrize("sprache", ["de", "en"])
def test_das_beispiel_auf_der_karte_geht_auch_wirklich(sprache):
    texte.setze(sprache)
    for namen in (NAMEN, {k: v for k, v in NAMEN.items() if k != "Doppelte"}, {"PDF": ["a.pdf"], "Bilder": ["b.png", "c.png"]}, {"Alles": [f"x{i}.zip" for i in range(9)]}, {"Alte Installer": ["a.exe"], "Neue Fotos": ["c.jpg"]}):
        s = karte(namen)
        if b := s.beispiel():
            wie, rest = s.nimm_aus(b)
            assert wie == "los" and 0 < len(rest.posten) < len(s.posten)
    assert karte().beispiel() == texte.T("sammel.ausser_pdf") and not karte({"Alles": ["a.zip", "b.zip"]}).beispiel()
    s = Sammlung("nachrichten", (Posten("Lea", text="x"), Posten("Tom", text="x")))
    assert "Tom" in s.beispiel() and [p.name for p in s.nimm_aus(s.beispiel())[1].posten] == ["Lea"]


def test_nachrichten_stehen_immer_ganz_da():
    lang = "Ich komme später. " * 60
    s = Sammlung("nachrichten", (Posten("Lea", text=lang), Posten("Tom", text="Hoi")))
    assert [(e["name"], e["text"]) for e in s.daten()["eintraege"]] == [("Lea", lang), ("Tom", "Hoi")] and lang in s.inhalt() and texte.kartensatz(s.aktion()) == "2 Nachrichten senden?"
