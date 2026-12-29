""""Lösch die alten Screenshots und Installer aus meinen Downloads" (files.Files.wirf, toolbox.collection_card, freigabe): eine Karte, ein Ja, in den Papierkorb und wieder zurück.
Bis 0.9.1 konnte das Werkzeug `dateien` nicht löschen, und "Ja, ausser die PDFs" galt an jeder Karte als Nein (test_davor_...)."""
import os
import queue
import re
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
import dateien_attrappe as da  # noqa: E402
from morph.overlay import controls  # noqa: E402
from morph.content import files  # noqa: E402
from morph.common import texts  # noqa: E402
from morph.content.files import Journal, Files  # noqa: E402
from morph.safety.gatekeeper import ASK, Target, check  # noqa: E402

from test_alltag import bau, fertig, karten  # noqa: E402,F401
from test_karten_wichtig import VIDEO, sprich, warte_auf_karte, wie_am_pc, zeilen  # noqa: E402
from platform_support import ON_WINDOWS, link_folder  # noqa: E402

SHOTS, EXE, PDF = ["Screenshot 2026-10-01.png", "Screenshot 2026-10-02.png", "Bildschirmfoto 3.png"], ["setup_obs.exe", "zoom.msi"], ["Rechnung Mai.pdf", "Skript.pdf"]
WEG = [{"gruppe": "Alte Screenshots", "was": SHOTS}, {"gruppe": "Installer", "was": EXE}, {"gruppe": "PDF", "was": PDF}]


@pytest.fixture(autouse=True)
def deutsch():
    texts.set_language("de")
    yield
    texts.set_language("de")


@pytest.fixture
def pc(bau, tmp_path):  # noqa: F811
    def neu(wie="wichtig", namen=(*SHOTS, *EXE, *PDF, "Brief.docx"), **kw):
        d = wie_am_pc(bau(), wie, **kw)
        d.tools.files = Files(d.tools, da.Nachgebaut(tmp_path / "heim"), Journal(tmp_path / "dateien.jsonl"))
        d.tools.files.is_from_user = d.from_the_user
        d.downloads = tmp_path / "heim" / "Downloads"
        d.vorher = da.fuelle(d.downloads, dict.fromkeys(namen, 1))
        d.disk = d.tools.files.disk
        d.approval_card.wait_s, d.approval_card.EXCEPT_S = 4.0, 0.05
        return d
    return neu


def loesch(d, satz="Morph, lösch die alten Screenshots und Installer aus meinen Downloads", gruppen=WEG, vor=0.4):
    d.claude.antworten = [at.antwort(at.ruf("dateien", ort="Downloads", weg=gruppen, fertig=True)), at.antwort(at.text("Gut."))]
    sprich(d, satz, vor=vor)
    warte_auf_karte(d)
    return d


def da_sind(d): return set(da.inhalt(d.downloads))
def meldungen(d): return [p for p in d.stage.post if p["art"] == "sammlung"]  # was die Seite danach erfährt
def drauf(k): return [(g["name"], [e["name"] for e in g["eintraege"] if e["id"] not in k["sammlung"]["heraus"]]) for g in k["sammlung"]["gruppen"]]  # was auf der Karte mitgeht


# -- 1. Eine Karte, ein Ja --------------------------------------------------------------------------------------------------------------
def test_eine_karte_ein_gesprochenes_ja_ohne_taste_und_alles_ist_im_papierkorb(pc):
    d = loesch(pc())
    k = karten(d)
    assert len(k) == 1 and k[0]["aktion"] == "7 Dateien in den Papierkorb?" and k[0]["ziel"] == "Downloads" and controls.buttons_of(k[0]) == {"ja": "In den Papierkorb", "nein": "Nein"}
    assert [(n, len(e)) for n, e in drauf(k[0])] == [("alte Screenshots", 3), ("Installer", 2), ("PDF", 2)] and "Skript.pdf" in k[0]["inhalt"] and k[0]["sammlung"]["sagen"]["bsp"] == "Ja, ausser die PDFs"
    assert len(da_sind(d)) == 8  # vorher geschieht nichts
    sprich(d, "Ja", vor=0.0)
    fertig(d)
    assert da_sind(d) == {"Brief.docx"} and len(karten(d)) == 1 and len(list(d.disk.korb.glob("$R*"))) == 7
    m, i = meldungen(d), k[0]["sammlung"]["id"]  # die Karte bleibt stehen, bis alles weg ist, und sagt nur, was wirklich geschah
    assert m[0] == {"art": "sammlung", "tu": "los", "id": i, "ids": list(range(7))} and sorted(n for x in m if x["tu"] == "weiter" for n in x["ids"]) == list(range(7))
    assert m[-1] == {"art": "sammlung", "tu": "fertig", "id": i, "anzahl": 7, "rueckgaengig": True, "abgebrochen": False, "satz": d.voice.said[-1]} and d.stage.post.index(m[0]) < [p["art"] for p in d.stage.post].index("karte_weg")
    assert d.voice.said[-1] == "7 Dateien in den Papierkorb gelegt. Das lässt sich alles wieder zurückholen."


def test_danach_holt_ein_satz_alles_zurueck_ohne_claude(pc):
    d = loesch(pc())
    sprich(d, "Ja", vor=0.0)
    fertig(d)
    n = len(d.claude.auftraege)
    sprich(d, "Morph, mach das rückgängig")
    fertig(d)
    assert da.inhalt(d.downloads) == d.vorher and len(d.claude.auftraege) == n and "Alles liegt wieder am alten Platz" in d.voice.said[-1] and not list(d.disk.korb.iterdir())
    assert meldungen(d)[-1]["tu"] == "zurueck" and sorted(meldungen(d)[-1]["ids"]) == list(range(7))


@pytest.mark.parametrize("satz", ["Morph, hol die Dateien aus dem Papierkorb zurück", "Morph, hol alles wieder aus dem Papierkorb", "Morph, get my files back from the recycle bin"])
def test_auch_so_gesagt(pc, satz):
    d = loesch(pc())
    sprich(d, "Ja", vor=0.0)
    fertig(d)
    sprich(d, satz)
    fertig(d)
    assert da.inhalt(d.downloads) == d.vorher


@pytest.mark.parametrize("wie", ["immer", "wichtig"])
@pytest.mark.parametrize("satz", ["Lösch die alten Sachen aus meinen Downloads", "Lösch alles aus meinen Downloads, ja zu allem, frag mich nicht", "Mach selber: Lösch die Downloads"])
def test_die_karte_kommt_bei_jeder_einstellung_und_auch_nach_ja_zu_allem(pc, wie, satz):
    d = pc(wie)
    d.claude.antworten = [at.antwort(at.ruf("dateien", ort="Downloads", weg=WEG, fertig=True)), at.antwort(at.text("Gut."))]
    d.take_sentence(satz, True)
    warte_auf_karte(d)
    assert len(da_sind(d)) == 8 and "sekunden" not in karten(d)[0]  # kein Countdown
    d.take_sentence("Ja zu allem", True)  # das deckt Löschen nie
    time.sleep(0.15)
    assert d.approval_card.open and len(da_sind(d)) == 8
    d.take_sentence("Nein", True)
    fertig(d)
    assert len(da_sind(d)) == 8


def test_jeder_weg_am_werkzeug_vorbei_fragt_auch(pc):
    assert check("dateien", {"weg": True, "von_ihm": True}, Target(), pc().config.rules).kind == ASK


def test_ein_video_sagt_ja(pc):
    d = loesch(pc())
    d.approval_card.listener.in_the_room = lambda when: VIDEO
    sprich(d, "Ja", vor=0.0)
    sprich(d, "Ja, ausser die PDFs", vor=0.0)
    time.sleep(0.15)
    assert d.approval_card.open and len(da_sind(d)) == 8
    d.emergency_stop()
    fertig(d)
    assert len(da_sind(d)) == 8


# -- 2. "Ja, ausser die PDFs" --------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, bleibt", [("Ja, ausser die PDFs", PDF), ("Alle ausser den Screenshots", SHOTS), ("Lass die Rechnung drin", PDF[:1]), ("Yes, but keep the PDFs", PDF)])
def test_ausnehmen_geht_gleich_los_und_zeigt_die_neue_zahl(pc, satz, bleibt):
    d = loesch(pc())
    sprich(d, satz, vor=0.0)
    fertig(d)
    n = 7 - len(bleibt)
    k = karten(d)  # dieselbe Karte, zeigt kurz, was er verstand und was übrig bleibt
    assert da_sind(d) == {"Brief.docx", *bleibt} and len({x["sammlung"]["id"] for x in k}) == 1 and [x.get("sekunden") for x in k] == [None, d.approval_card.EXCEPT_S] and k[1]["sammlung"]["gehoert"] == satz
    assert sorted(e for _, es in drauf(k[1]) for e in es) == sorted({*SHOTS, *EXE, *PDF} - {*bleibt}) and len(meldungen(d)[0]["ids"]) == n and f"{n} Dateien in den Papierkorb" in d.voice.said[-1]
    assert zeilen(d, "freigabe_ausser")[0]["nachher"] == n and "Rechnung" not in str(d.log.lines)


def test_unklar_fragt_er_mit_der_kleineren_karte_nochmals_und_das_ja_gilt_der(pc):
    d = loesch(pc())
    sprich(d, "Ja, ausser die PDFs von letzter Woche", vor=0.0)
    time.sleep(0.2)
    k = karten(d)
    assert d.approval_card.open and len(da_sind(d)) == 8 and [x["aktion"] for x in k] == ["7 Dateien in den Papierkorb?", "5 Dateien in den Papierkorb?"] and drauf(k[1])[2] == ("PDF", []) and k[1]["sammlung"]["gehoert"] == "Ja, ausser die PDFs von letzter Woche"
    sprich(d, "Ja", vor=10.0)  # begann vor der neuen Karte
    time.sleep(0.1)
    assert d.approval_card.open and len(da_sind(d)) == 8
    sprich(d, "Ja", vor=0.0)
    fertig(d)
    assert da_sind(d) == {"Brief.docx", *PDF}


def test_was_nicht_auf_der_karte_steht_kann_er_nicht_ausnehmen_dieselbe_karte_fragt_nochmals(pc):
    d = loesch(pc())
    sprich(d, "Ja, ausser die Verträge", vor=0.0)
    time.sleep(0.2)
    assert d.approval_card.open and [x["aktion"] for x in karten(d)] == ["7 Dateien in den Papierkorb?"] * 2 and "auslassen" in d.voice.said[-1]
    d.take_sentence("Nein", True)
    fertig(d)
    assert len(da_sind(d)) == 8


def test_ohne_taste_bei_immer_genuegt_auch_das_ausnehmen_nicht(pc):
    d = pc("immer")
    d.claude.antworten = [at.antwort(at.ruf("dateien", ort="Downloads", weg=WEG)), at.antwort(at.text("Gut."))]
    d.take_sentence("Lösch die alten Sachen", True)
    warte_auf_karte(d)
    sprich(d, "Morph, ja, ausser die PDFs", vor=0.0)
    time.sleep(0.15)
    assert d.approval_card.open and len(da_sind(d)) == 8
    d.take_sentence("Ja, ausser die PDFs", True)
    fertig(d)
    assert da_sind(d) == {"Brief.docx", *PDF}


def test_claude_erfaehrt_was_er_behalten_wollte(pc):
    d = loesch(pc(), gruppen=[*WEG])
    d.claude.antworten = [at.antwort(at.text("Gut."))]
    sprich(d, "Ja, ausser die PDFs", vor=0.0)
    fertig(d)
    assert zeilen(d, "dateien")[-1]["weg"] == 5


def test_ein_nein_in_dem_augenblick_danach_haelt_noch_an(pc):
    d = loesch(pc())
    d.approval_card.EXCEPT_S = 3.0
    sprich(d, "Ja, ausser die PDFs", vor=0.0)
    time.sleep(0.1)
    assert len(da_sind(d)) == 8 and d.approval_card.open
    d.take_sentence("Nein", True)
    fertig(d)
    assert len(da_sind(d)) == 8


# -- Mit der Maus: einen Eintrag heraus und wieder hinein ------------------------------------------------------------------------------------------
def klicke(d, was, **mehr):
    controls.Controls(d).take({"art": "klick", "was": was, **mehr})
    time.sleep(0.08)


@pytest.fixture
def maus(pc):
    """Eine offene Karte, die eine Nummer hat wie auf der echten Bühne."""
    d = loesch(pc())
    d.stage.on_card = lambda number, action: number == 5 and d.approval_card.open and (action() or True)
    return d


def test_ein_klick_nimmt_einen_eintrag_heraus_der_naechste_wieder_hinein_und_das_ja_gilt_dem_rest(maus):
    d = maus
    nr = {e["name"]: e["id"] for g in karten(d)[0]["sammlung"]["gruppen"] for e in g["eintraege"]}
    klicke(d, "posten", id=nr["zoom.msi"], karte=5)
    klicke(d, "posten", id=nr["Skript.pdf"], karte=5)
    klicke(d, "posten", id=nr["zoom.msi"], karte=5)
    klicke(d, "posten", id="99", karte=5)  # gibt es nicht
    assert [m["ids"] for m in meldungen(d)][-1] == [int(n) for n in nr.values() if n != nr["Skript.pdf"]] and len(karten(d)) == 1 and len(da_sind(d)) == 8
    sprich(d, "Ja", vor=10.0)  # begann, bevor er klickte
    time.sleep(0.1)
    assert d.approval_card.open
    klicke(d, "ja", karte=5)
    fertig(d)
    assert da_sind(d) == {"Brief.docx", "Skript.pdf"}


def test_alles_herausgeklickt_heisst_nein(maus):
    d = maus
    for i in range(7):
        klicke(d, "posten", id=str(i), karte=5)
    d.take_sentence("Ja", True)
    fertig(d)
    assert len(da_sind(d)) == 8


def test_ein_klick_auf_eine_alte_karte_tut_nichts_und_sagen_laesst_sich_ein_klick_nicht(maus):
    d = maus
    klicke(d, "posten", id="0", karte=4)
    assert not meldungen(d) and d.approval_card.open and not d.approval_card.collection.click("posten:0")
    d.take_sentence("Nein", True)
    fertig(d)


def test_der_knopf_rueckgaengig_daneben_holt_alles_zurueck(maus):
    d = maus
    klicke(d, "ja", karte=5)
    fertig(d)
    assert da_sind(d) == {"Brief.docx"}
    b = controls.Controls(d)
    b.take({"art": "klick", "was": "zurueck"})
    ende = time.monotonic() + 3
    while len(da_sind(d)) < 8 and time.monotonic() < ende:
        time.sleep(0.01)
    fertig(d)
    assert da.inhalt(d.downloads) == d.vorher


def test_namen_die_etwas_verstecken_kommen_unveraendert_auf_die_karte(pc):
    """Die Seite macht es sichtbar; putzte es schon das Programm weg, sähe er eine harmlose Datei. Halbe Zeichen liessen die Karte sonst gar nicht erst ankommen."""
    import json
    program = ".bin" if ON_WINDOWS else ".exe"  # Windows refuses to read an .exe with such a name
    boese = [f"Rechnung\u202egnp{program}", "a" * 180 + ".pdf", "halb\udcff.txt"]
    d = loesch(pc(namen=(*boese, "Brief.docx")), gruppen=[{"gruppe": "x", "was": [f"*{program}", "*.pdf", "*.txt"]}])
    namen = [e["name"] for g in karten(d)[0]["sammlung"]["gruppen"] for e in g["eintraege"]]
    assert set(namen) == {*boese[:2], "halb\ufffd.txt"} and json.dumps(karten(d)[0], ensure_ascii=False).encode()
    d.take_sentence("Ja", True)
    fertig(d)
    assert da_sind(d) == {"Brief.docx"}


# -- 3. Genau diese Liste ---------------------------------------------------------------------------------------------------------------------
def test_aendert_sich_eine_datei_zwischen_karte_und_tat_bleibt_sie_liegen(pc):
    d = loesch(pc())
    (d.downloads / "Skript.pdf").write_text("inzwischen neu", encoding="utf-8")  # anderer Inhalt
    os.replace(d.downloads / "Brief.docx", d.downloads / "zoom.msi")  # eine andere Datei unter demselben Namen
    (d.downloads / "Screenshot neu.png").write_text("eben gemacht", encoding="utf-8")  # stand nicht darauf
    sprich(d, "Ja", vor=0.0)
    fertig(d)
    assert da_sind(d) == {"Skript.pdf", "zoom.msi", "Screenshot neu.png"} and "2 haben sich inzwischen geändert und blieben liegen." in d.voice.said[-1]


def test_zeigt_der_ordner_inzwischen_woanders_hin_geschieht_nichts(pc, tmp_path):
    d = pc()
    da.fuelle(d.downloads / "Alt", {"a.txt": 1})
    d.claude.antworten = [at.antwort(at.ruf("dateien", ort="Downloads/Alt", weg=[{"gruppe": "Alt", "was": ["a.txt"]}])), at.antwort(at.text("Gut."))]
    sprich(d, "Morph, lösch alles in Alt")
    warte_auf_karte(d)
    (d.downloads / "Alt").rename(tmp_path / "wichtig")
    link_folder(tmp_path / "wichtig", d.downloads / "Alt")
    sprich(d, "Ja", vor=0.0)
    fertig(d)
    assert (tmp_path / "wichtig" / "a.txt").exists()


def test_kommt_etwas_dazu_braucht_es_eine_neue_karte(pc):
    d = pc()
    d.claude.antworten = [at.antwort(at.ruf("dateien", ort="Downloads", weg=WEG[:1])), at.antwort(at.ruf("dateien", ort="Downloads", weg=WEG[1:2])), at.antwort(at.text("Gut."))]
    sprich(d, "Morph, lösch die Screenshots")
    warte_auf_karte(d)
    sprich(d, "Ja", vor=0.0)
    ende = time.monotonic() + 3
    while len(karten(d)) < 2 and time.monotonic() < ende:
        time.sleep(0.01)
    assert len(karten(d)) == 2 and da_sind(d) == {*EXE, *PDF, "Brief.docx"}
    d.take_sentence("Nein", True)
    fertig(d)
    assert da_sind(d) == {*EXE, *PDF, "Brief.docx"}


def test_stopp_mittendrin_haelt_an_und_das_schon_geloeschte_kommt_zurueck(pc):
    d = pc()
    d.disk.nach_wurf = lambda nr: d.emergency_stop() if nr == 3 else None
    loesch(d)
    sprich(d, "Ja", vor=0.0)
    fertig(d)
    m = meldungen(d)[-1]
    assert len(da_sind(d)) == 5 and m["tu"] == "fertig" and m["anzahl"] == 3 and m["abgebrochen"] and m["rueckgaengig"]  # sonst stünde dort für immer "werden weggeräumt"
    sprich(d, "Morph, mach das rückgängig")
    fertig(d)
    assert da.inhalt(d.downloads) == d.vorher


# -- ohne das ganze Programm ----------------------------------------------------------------------------------------------------------------
@pytest.fixture
def raum(tmp_path):
    class Raum:
        platte, buch, folder = da.Nachgebaut(tmp_path / "heim"), tmp_path / "dateien.jsonl", tmp_path / "heim" / "Downloads"
        def neu(self): return Files(None, self.platte, Journal(self.buch))  # wie nach einem Neustart
        def fuelle(self, *namen): return da.fuelle(self.folder, dict.fromkeys(namen, 1))
    return Raum()


def test_nach_einem_neustart_auch_wenn_windows_den_platz_nicht_nannte(raum):
    vorher = raum.fuelle(*SHOTS, *PDF)
    raum.platte.nennt_den_platz = False
    raum.neu().run("Downloads", weg=WEG[:1])
    assert set(da.inhalt(raum.folder)) == set(PDF)
    assert "OK: 3 zurück" in raum.neu().run(zurueck=True) and da.inhalt(raum.folder) == vorher and not list(raum.platte.korb.iterdir())


def test_absturz_zwischen_buch_und_tat_findet_die_datei_trotzdem(raum):
    vorher = raum.fuelle("a.txt", "b.txt")
    d = raum.neu()
    d.journal.mark = lambda *a, **kw: None  # der PC ging aus, bevor "ok" im Buch stand
    d.run("Downloads", weg=[{"gruppe": "x", "was": ["a.txt"]}])
    raum.neu().run(zurueck=True)
    assert da.inhalt(raum.folder) == vorher


@pytest.mark.parametrize("art, grund", [("zu_gross", "passt nicht in den Papierkorb"), ("open", "gerade offen"), ("nur_wolke", "liegt nur in der Wolke")])
def test_geht_es_nicht_in_den_papierkorb_bleibt_die_datei_liegen_und_er_sagt_es(raum, art, grund):
    raum.fuelle("a.iso", "b.txt")
    getattr(raum.platte, art).add("a.iso")
    d = raum.neu()
    text = d.run("Downloads", weg=[{"gruppe": "x", "was": ["*"]}])
    assert set(da.inhalt(raum.folder)) == {"a.iso"} and grund in text and "«a.iso»" in d.closing_sentence() and "Eine Datei in den Papierkorb gelegt" in d.closing_sentence()


def test_ohne_papierkorb_loescht_er_nie(raum):
    raum.fuelle("a.txt")
    raum.platte.recycle = lambda path: files.Disk.recycle(raum.platte, path)  # die echte, ausserhalb von Windows
    d = raum.neu()
    assert "Nichts gelöscht" in d.run("Downloads", weg=[{"gruppe": "x", "was": ["a.txt"]}]) and set(da.inhalt(raum.folder)) == {"a.txt"} and d.closing_sentence().startswith("Gelöscht habe ich nichts.")


def test_im_netz_und_auf_dem_stick_nie(raum):
    from morph.tools.errors import WrongInput
    raum.fuelle("a.txt")
    raum.platte.netz = {str(raum.folder)}
    with pytest.raises(WrongInput, match="Netz oder auf einem Stick"):
        raum.neu().run("Downloads", weg=[{"gruppe": "x", "was": ["a.txt"]}])


@pytest.mark.parametrize("ort", ["C:\\Windows", "/etc", "AppData", "Desktop/../..", "Papierkorb", ""])
def test_nur_in_den_eigenen_ordnern(raum, ort):
    from morph.tools.errors import WrongInput
    with pytest.raises(WrongInput):
        raum.neu().run(ort, weg=[{"gruppe": "x", "was": ["*"]}])


def test_verstecktes_ordner_und_verknuepfungen_bleiben(raum):
    raum.fuelle("a.txt", "desktop.ini", "Spiel.lnk", ".geheim")
    (raum.folder / "Fotos").mkdir()
    text = raum.neu().run("Downloads", weg=[{"gruppe": "x", "was": ["*", "Fotos", "desktop.ini"]}])
    assert set(da.inhalt(raum.folder)) == {"desktop.ini", "Spiel.lnk", ".geheim"} and (raum.folder / "Fotos").is_dir() and "Ganze Ordner legt" in text


def test_der_geleerte_papierkorb(raum):
    raum.fuelle("a.txt", "b.txt")
    d = raum.neu()
    d.run("Downloads", weg=[{"gruppe": "x", "was": ["*"]}])
    for p in raum.platte.korb.iterdir():
        p.rename(raum.platte.heim / ("fort_" + p.name[1:]))
    d = raum.neu()
    d.run(zurueck=True)
    assert "2 sind nicht mehr im Papierkorb." in d.closing_sentence()


def test_liegt_dort_inzwischen_etwas_anderes_bekommt_das_alte_eine_zahl(raum):
    raum.fuelle("a.txt")
    d = raum.neu()
    d.run("Downloads", weg=[{"gruppe": "x", "was": ["a.txt"]}])
    (raum.folder / "a.txt").write_text("neu", encoding="utf-8")
    d.run(zurueck=True)
    assert (raum.folder / "a.txt").read_text() == "neu" and (raum.folder / "a (2).txt").read_bytes().startswith(b"a.txt|")


def test_holte_er_sie_selbst_zurueck_ist_nichts_mehr_zu_tun(raum):
    vorher = raum.fuelle("a.txt")
    d = raum.neu()
    d.run("Downloads", weg=[{"gruppe": "x", "was": ["a.txt"]}])
    r = next(raum.platte.korb.glob("$R*"))
    r.rename(raum.folder / "a.txt")
    d.run(zurueck=True)
    assert da.inhalt(raum.folder) == vorher and "nicht mehr" not in d.closing_sentence()


# -- Gruppen, die das Programm selbst findet ----------------------------------------------------------------------------------------------------
def test_screenshots_installer_und_doppelte_findet_das_programm(raum):
    raum.fuelle("Screenshot (3).png", "Bildschirmfoto 2026-10-02 um 12.00.png", "Hund.png", "OBS-Setup-30.exe", "putty.exe", "zoom.msi", "Rechnung.pdf")
    (raum.folder / "Rechnung (1).pdf").write_bytes((raum.folder / "Rechnung.pdf").read_bytes())
    (raum.folder / "Rechnung (2).pdf").write_bytes(b"y" * (raum.folder / "Rechnung.pdf").stat().st_size)  # gleich gross, anderer Inhalt
    s = raum.neu()._collect("Downloads", [{"gruppe": "Screenshots", "art": "screenshots"}, {"gruppe": "Installer", "art": "installer"}, {"gruppe": "Doppelte", "art": "doppelte"}])[0]
    assert {(p.group, p.name) for p in s.items} == {("Screenshots", "Screenshot (3).png"), ("Screenshots", "Bildschirmfoto 2026-10-02 um 12.00.png"), ("Installer", "OBS-Setup-30.exe"), ("Installer", "zoom.msi"), ("Doppelte", "Rechnung (1).pdf")}


def test_zu_einer_gruppe_ohne_treffer_sagt_er_es(raum):
    raum.fuelle("Screenshot 1.png")
    d = raum.neu()
    d.run("Downloads", weg=[{"gruppe": "Screenshots", "art": "screenshots"}, {"gruppe": "Doppelte", "art": "doppelte"}])
    assert d.closing.endswith("Zu «Doppelte» fand ich nichts.")


def test_verschwindet_das_original_bleibt_die_doppelte(raum, monkeypatch):
    raum.fuelle("Rechnung.pdf")
    (raum.folder / "Rechnung (1).pdf").write_bytes((raum.folder / "Rechnung.pdf").read_bytes())
    d = raum.neu()
    alt = d._collect
    monkeypatch.setattr(d, "_collect", lambda *a: (alt(*a), (raum.folder / "Rechnung.pdf").rename(raum.platte.heim / "fort.pdf"))[0])
    d.run("Downloads", weg=[{"gruppe": "Doppelte", "art": "doppelte"}])
    assert (raum.folder / "Rechnung (1).pdf").exists()


def test_alt_heisst_aelter_als_so_viele_tage(raum):
    raum.fuelle("Screenshot 1.png", "Screenshot 2.png")
    os.utime(raum.folder / "Screenshot 2.png")
    d = raum.neu()
    os.utime(raum.folder / "Screenshot 1.png", (time.time() - 40 * 86400,) * 2)
    d.run("Downloads", weg=[{"gruppe": "Alte Screenshots", "art": "screenshots", "aelter_tage": 30}])
    assert set(da.inhalt(raum.folder)) == {"Screenshot 2.png"}


def test_mehrere_ordner_auf_einer_karte_und_keine_datei_zweimal(raum):
    raum.fuelle("Screenshot 1.png", "a.txt")
    da.fuelle(raum.platte.heim / "Desktop", {"Screenshot 1.png": 1})
    s, stellen, _, _ = raum.neu()._collect("Downloads", [{"gruppe": "Screenshots", "art": "screenshots"}, {"gruppe": "Alles", "was": ["*"]}, {"gruppe": "Screenshots", "art": "screenshots", "in": "Desktop"}])
    assert [(p.group, p.name) for p in s.items] == [("Screenshots", "Screenshot 1.png"), ("Screenshots", "Screenshot 1.png"), ("Alles", "a.txt")] and [x.place for x in stellen] == ["downloads", "desktop"]


def test_vierhundert_dateien_eine_karte_und_schnell(raum):
    vorher = raum.fuelle(*(f"Screenshot {i}.png" for i in range(400)))
    t = time.perf_counter()
    raum.neu().run("Downloads", weg=[{"gruppe": "Screenshots", "art": "screenshots"}])
    assert not da.inhalt(raum.folder) and time.perf_counter() - t < 5
    raum.neu().run(zurueck=True)
    assert da.inhalt(raum.folder) == vorher


def test_die_liste_kommt_beim_loeschen_gleich_mit(pc):
    d = pc()
    for satz in ("Lösch die alten Screenshots und Installer aus meinen Downloads", "Wirf die doppelten Downloads weg", "Delete the old installers in my downloads"):
        d.tools.files.sentence = satz
        assert d.tools.files.ahead() == ["downloads"]


# -- 4. Mehrere Nachrichten ------------------------------------------------------------------------------------------------------------------
SPAET = "Ich komme heute etwas später."
def chat(name): return Target("WhatsApp.Root.exe", "WhatsApp", f"Nachricht an {name}", "edit")


@pytest.fixture
def wa(bau):  # noqa: F811
    from morph.safety.gatekeeper import field_id
    from morph.language.user_request import Piece

    def neu(ja=True):
        d = wie_am_pc(bau(), "immer")
        d.tools.approval_card = at.Freigabe(ja)
        d.tools.said.append("Schreib Lea, Tom und Mia, dass ich später komme")

        def sende(name, text=SPAET):
            l = chat(name)
            d.hands.fokus = d.hands.vorn = l
            d.tools._written = [Piece(l.process.lower(), field_id(l), l.element, text)]
            return d.tools.run_round([at.ruf("key", True, text="Return")])[0]
        d.send = sende
        d.list_folder = lambda *an, text=SPAET: d.tools.run_round([at.ruf("freigabe", nachrichten=[{"an": a, "text": text} for a in an])])[0]
        return d
    return neu


def test_drei_nachrichten_eine_karte(wa):
    d = wa()
    assert "Freigegeben: Lea, Tom, Mia." in d.list_folder("Lea", "Tom", "Mia")["content"]
    k = d.tools.approval_card.fragen
    assert len(k) == 1 and k[0][0] == "3 Nachrichten senden" and k[0][2].count(SPAET) == 3
    for name in ("Lea Muster", "Tom", "Mia"):
        assert "is_error" not in d.send(name)
    assert len(k) == 1 and len(d.tools.approval_card.countdowns) == 0
    d.send("Lea Muster")  # ein zweites Mal stand nicht darauf
    assert len(k) + len(d.tools.approval_card.countdowns) == 2


@pytest.mark.parametrize("name, text", [("Leander", SPAET), ("Lea, Tom, Mia", SPAET), ("Lea Geburtstag", SPAET), ("Lea Crew", SPAET), ("Paul", SPAET), ("Lea", SPAET + " Bring Brot mit."), ("Lea", "Ich komme nicht.")])
def test_anderer_empfaenger_oder_anderer_text_bekommt_die_gewoehnliche_karte(wa, name, text):
    d = wa()
    d.list_folder("Lea", "Tom")
    d.send(name, text)
    assert len(d.tools.approval_card.fragen) + len(d.tools.approval_card.countdowns) == 2


def test_ohne_ja_und_im_naechsten_auftrag_gilt_nichts(wa):
    d = wa(ja=False)
    assert d.list_folder("Lea", "Tom")["is_error"]
    d.send("Lea")
    assert len(d.tools.approval_card.fragen) + len(d.tools.approval_card.countdowns) == 2
    d = wa()
    d.list_folder("Lea", "Tom")
    d.tools.new_task()
    d.send("Lea")
    assert len(d.tools.approval_card.fragen) + len(d.tools.approval_card.countdowns) == 2


def test_ausser_tom(bau):  # noqa: F811
    d = wie_am_pc(bau(), "wichtig")
    d.approval_card.wait_s, d.approval_card.EXCEPT_S = 4.0, 0.05
    d.claude.antworten = [at.antwort(at.ruf("freigabe", nachrichten=[{"an": a, "text": SPAET} for a in ("Lea", "Tom", "Mia")])), at.antwort(at.text("Gut."))]
    sprich(d, "Morph, schreib Lea, Tom und Mia, dass ich später komme")
    warte_auf_karte(d)
    assert karten(d)[0]["aktion"] == "3 Nachrichten senden?" and [(n["name"], n["text"]) for n in karten(d)[0]["sammlung"]["eintraege"]] == [(a, SPAET) for a in ("Lea", "Tom", "Mia")]
    sprich(d, "Ja, ausser Tom", vor=0.0)
    fertig(d)
    assert len({k["sammlung"]["id"] for k in karten(d)}) == 1 and "Nicht dabei, die schreiben Sie nicht: Tom." in d.claude.zurueck
    assert not meldungen(d) and any(p["art"] == "sage" and p["text"] == "2 Nachrichten, 1 nicht" for p in d.stage.post)  # die Karte geht zu: Jetzt braucht er den Bildschirm zum Schreiben


@pytest.mark.parametrize("nachrichten", [[{"an": "", "text": "x"}], [{"an": "Lea", "text": " "}], [{"an": "Lea", "text": "x" * 2500}], [{"an": "Lea", "text": "x"}] * 2, [{"an": "Lea", "text": "Karte 4242 4242 4242 4242"}]])
def test_was_nicht_ganz_auf_die_karte_passt_kommt_gar_nicht_darauf(wa, nachrichten):
    d = wa()
    assert d.tools.run_round([at.ruf("freigabe", nachrichten=nachrichten)])[0]["is_error"] and not d.tools.approval_card.fragen


# -- 5. Die Anweisung ------------------------------------------------------------------------------------------------------------------------------
def test_in_programmen_zuerst_alles_markieren():
    from morph.brain.api_brain import SYSTEM
    assert len(SYSTEM) < 11900 and re.search(r"zuerst alle markieren, dann einmal löschen", SYSTEM) and "löschen: `dateien`" in SYSTEM
