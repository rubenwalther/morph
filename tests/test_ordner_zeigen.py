""""Er hat Background Information, dass er Dinge sieht, die ich nicht sehe, zum Beispiel über den Dateibrowser", "ich glaube, er sieht auch nur zu Users". Arbeitet er in einem Ordner, geht
der im Explorer auf; und er sieht jeden Ordner auf den festen Platten, ausser den gesperrten. Ausserhalb der sechs Orte ordnet er nur nach einer Sammelkarte. Ohne Taste, mit Namen, wie auf seinem PC."""
import os
import time
from pathlib import Path

import pytest

import attrappen as at
import dateien_attrappe as da
from dirigent import dateien, windows as w
from dirigent.dateien import Buch, Dateien
from dirigent.pfoertner import Lage
from test_alltag import bau, karten  # noqa: F401
from test_dateien import geht_nicht
from test_ohne_festen_satz import deutsch, ruft  # noqa: F401
from test_ohne_festen_satz import pc as mit_namen  # noqa: F401
from test_ohnemodi import morph, uni  # noqa: F401
from test_pruefung_v7 import bis


@pytest.fixture
def pc(mit_namen, tmp_path):  # noqa: F811
    """Sein PC mit einer zweiten Platte. d.gezeigt: welche Ordner im Explorer aufgingen."""
    d = mit_namen()
    platte = da.Nachgebaut(tmp_path / "heim")
    x = d.werkzeuge.dateien = Dateien(d.werkzeuge, platte, Buch(tmp_path / "dateien.jsonl"))
    x.von_ihm, d.gezeigt, d.werkzeuge.gerade.sende = d.von_ihm, [], d.buehne.sende
    x.fenster = lambda pfad: d.gezeigt.append(pfad) or True
    d.platte, d.fotos = platte, tmp_path / "D" / "Fotos"
    da.fuelle(d.fotos, {"IMG_1.jpg": 1, "IMG_2.jpg": 1, "Vertrag.pdf": 1, "Notiz.txt": 1})
    da.fuelle(tmp_path / "heim" / "Downloads", {"a.pdf": 1, "b.pdf": 1})
    return d


def stand(d): return [p["text"] for p in d.buehne.post if p["art"] == "stand"]
def sieh(ort, **kw): return at.ruf("dateien", ort=str(ort), **kw)


# -- 1. Man sieht, was er sieht ------------------------------------------------------------------------------------------------------------------------
def test_der_ordner_geht_auf_und_die_zeile_steht_an_der_figur(pc):
    d = pc
    zurueck = ruft(d, "was liegt so in meinen Downloads rum", sieh("Downloads"), sagt="Zwei PDF.")
    assert d.gezeigt == [str(d.platte.heim / "Downloads")] and "Downloads, 2 Dateien" in stand(d) and "Im Explorer liegt «Downloads» jetzt vorn" in zurueck and not karten(d)
    ruft(d, "räum die mal auf", sieh("Downloads"), sieh("Downloads", ordnen=[{"ordner": "PDF", "was": ["*.pdf"]}], fertig=True))
    assert len(d.gezeigt) == 2 and (d.platte.heim / "Downloads" / "PDF" / "a.pdf").exists()  # ein Fenster je Auftrag, auch wenn er ansieht und ordnet
    ruft(d, "und jetzt wieder zurück das Ganze", sieh("Downloads", still=True))
    assert len(d.gezeigt) == 2  # nur nebenbei für sich


def test_geht_es_nicht_auf_oder_ist_es_nicht_sein_auftrag_arbeitet_er_trotzdem(pc):
    d = pc
    d.werkzeuge.dateien.fenster = lambda pfad: 1 / 0
    assert "a.pdf" in ruft(d, "schau in die Downloads", sieh("Downloads"))
    d.werkzeuge.dateien.fenster = lambda pfad: d.gezeigt.append(pfad) or False
    d.zurueck_an_claude.clear()
    assert "Im Explorer" not in ruft(d, "schau in die Downloads", sieh("Downloads")) and len(d.gezeigt) == 1
    d.werkzeuge.dateien.von_ihm = lambda: False  # "Hör immer zu": Der Fernseher macht ihm keine Fenster auf
    ruft(d, "schau in die Downloads", sieh("Downloads"))
    assert len(d.gezeigt) == 1


class Blick:
    """addons.Blick, so weit dateien.py ihn kennt: schreibt mit."""
    def __init__(self): self.kam, self.wo = [], None
    def passt(self, wo): return self.wo == wo
    def zeige(self, wo, ordner, namen, zuerst=()): self.wo, _ = wo, self.kam.append(("zeige", ordner, namen, list(zuerst))); return True
    def meint(self, namen): self.kam.append(("meint", sorted(namen)))
    def bewegt(self, name, ziel): self.kam.append(("bewegt", name, ziel))


def test_geht_der_ordner_nicht_auf_zeigt_der_ordnerblick_was_geschieht_und_nie_beides(pc):
    d = pc
    b = d.werkzeuge.dateien.blick = Blick()
    ordnen = [{"ordner": "PDF", "was": ["a.pdf"]}]
    ruft(d, "räum die Downloads auf", sieh("Downloads"), sieh("Downloads", ordnen=ordnen, fertig=True))
    assert d.gezeigt and not b.kam  # der Explorer ist auf
    d.werkzeuge.dateien.fenster = lambda pfad: False
    ruft(d, "räum die Downloads weiter auf", sieh("Downloads"), sieh("Downloads", ordnen=[{"ordner": "PDF", "was": ["b.pdf"]}], fertig=True))
    assert b.kam == [("zeige", "Downloads", [("PDF", "ordner"), ("b.pdf", "datei")], []), ("meint", ["b.pdf"]), ("bewegt", "b.pdf", "PDF")]
    b.kam, b.wo = [], None
    ruft(d, "schau kurz selber nach", sieh("Downloads", still=True))
    d.werkzeuge.dateien.von_ihm = lambda: False
    ruft(d, "schau in die Downloads", sieh("Downloads"))
    assert not b.kam  # nebenbei für sich, oder der Auftrag ist nicht sicher von ihm: Dann sieht niemand etwas
    b.bewegt = lambda *a: 1 / 0
    d.werkzeuge.dateien.von_ihm = lambda: True
    da.fuelle(d.platte.heim / "Downloads", {"c.pdf": 1})
    ruft(d, "räum die Downloads auf", sieh("Downloads", ordnen=[{"ordner": "PDF", "was": ["c.pdf"]}], fertig=True))
    assert (d.platte.heim / "Downloads" / "PDF" / "c.pdf").exists()  # daran scheitert nichts


@pytest.mark.parametrize("prozess, titel, voll, spiel, darf", [("Code.exe", "a.py", False, False, True), ("vlc.exe", "Film.mkv - VLC media player", True, False, True), ("chrome.exe", "Film - Netflix - Google Chrome", True, False, True),
                                                               ("POWERPNT.EXE", "Quartal.pptx", True, False, False), ("spiel.exe", "Spiel", True, True, False)])
def test_dateinamen_stehen_nie_in_einer_praesentation_oder_im_spiel(pc, prozess, titel, voll, spiel, darf):
    d = pc
    d.w, d.haende.vorn, d._spiel = at.N(vollbild=lambda: voll), Lage(prozess, titel), spiel
    assert d.darf_blicken() is darf


@pytest.mark.parametrize("prozess, titel, voll, ton, auf", [
    ("Code.exe", "a.py - Visual Studio Code", False, "ton", True), ("chrome.exe", "Rust in 100 Sekunden - YouTube - Google Chrome", False, "ton", False), ("chrome.exe", "Rust in 100 Sekunden - YouTube - Google Chrome", False, "still", True),
    ("vlc.exe", "Film.mkv - VLC media player", False, "unbekannt", False), ("spiel.exe", "Spiel", True, "still", False)])
def test_nie_vor_ein_spiel_oder_ein_video(pc, monkeypatch, prozess, titel, voll, ton, auf):
    d = pc
    d.w = at.N(vollbild=lambda: voll, explorer_zeigen=lambda pfad, unseres: 77)
    d.haende.vorn = Lage(prozess, titel)
    d.freigabe.horcher = at.N(uhr=time.monotonic, seit=lambda wann: (ton, ""))
    assert d.ordner_zeigen("D:\\Fotos") is auf and d._ordnerfenster == (77 if auf else 0)


class Explorer:
    """Die Fenster des Explorers, wie Shell.Application sie nennt. fenster: Nummer -> Pfade seiner Tabs, der erste ist vorn."""

    def __init__(self, monkeypatch, fenster):
        self.fenster, self.vorn, self.neu = {h: list(p) for h, p in fenster.items()}, [], []
        monkeypatch.setattr(w, "_explorer", self.lies)
        monkeypatch.setattr(w, "titel_von", lambda h: os.path.basename(self.fenster[h][0]) + " \u2013 Explorer")
        monkeypatch.setattr(w, "nach_vorn", lambda h: self.vorn.append(h) or True)

    def lies(self, hwnd, lies):
        def tab(h, i):
            return at.N(HWND=h, Document=at.N(Folder=at.N(Self=at.N(Path=self.fenster[h][i]))), Navigate2=lambda p: self.fenster[h].__setitem__(i, p))
        return [lies(tab(h, i)) for h in self.fenster if hwnd in (None, h) for i in range(len(self.fenster[h]))]

    def oeffne(self, pfad):
        self.neu.append(pfad)
        self.fenster[900 + len(self.neu)] = [pfad]


def test_ein_einziges_explorer_fenster(monkeypatch):
    e = Explorer(monkeypatch, {5: ["/x/Fotos"], 6: ["/x/Uni", "/x/Musik"]})
    assert w.explorer_zeigen("/x/Fotos/", oeffne=e.oeffne) == 5 and e.vorn == [5] and not e.neu  # schon offen: nur nach vorn
    unseres = w.explorer_zeigen("/x/Downloads", oeffne=e.oeffne)
    assert unseres == 901 and e.neu == ["/x/Downloads"] and e.fenster[5] == ["/x/Fotos"]  # seine eigenen Fenster bleiben, wie sie sind
    assert w.explorer_zeigen("/x/Bilder", unseres, oeffne=e.oeffne) == 901 and e.fenster[901] == ["/x/Bilder"] and len(e.neu) == 1  # dasselbe nochmals
    assert w.explorer_zeigen("/x/Uni", oeffne=e.oeffne) == 6  # vorn unter mehreren Tabs
    assert w.explorer_zeigen("/x/Musik", 901, oeffne=e.oeffne) == 901  # dort liegt der Ordner hinten: nicht anrühren
    del e.fenster[901]  # er hat es zugemacht
    assert w.explorer_zeigen("/x/Neu", 901, oeffne=e.oeffne) == 902 and w.explorer_zeigen("/x/Nie", 0, 0.0, oeffne=lambda p: None) == 0


# -- 2. Weiter als Users ---------------------------------------------------------------------------------------------------------------------------------
def test_er_sieht_jeden_ordner_auf_den_platten(pc):
    d = pc
    zurueck = ruft(d, "was hab ich auf der D Platte bei den Fotos", sieh(d.fotos.parent), sieh(d.fotos), sagt="Vier Dinge.")
    assert "Fotos" in zurueck and "IMG_1.jpg" in zurueck and "Vertrag.pdf" in zurueck and not karten(d) and "Fotos, 4 Dateien" in stand(d) and d.gezeigt == [str(d.fotos.parent), str(d.fotos)]


@pytest.mark.parametrize("wo", [".ssh", "AppData/Local/Google/Chrome/User Data", "AppData/Roaming/Mozilla/x", "AppData/Roaming/Microsoft/Credentials", "Passwörter", "KeePass", "Morph", "AppData/Local/Dirigent"])
def test_gesperrtes_sieht_er_nie_an(pc, wo):
    d = pc
    (d.platte.heim / wo / "x").mkdir(parents=True)
    zurueck = ruft(d, "schau mal, was da drin liegt", sieh(d.platte.heim / wo))
    assert "nie hinein" in zurueck and not d.gezeigt
    os.symlink(d.platte.heim / wo, d.fotos.parent / "Harmlos")  # auch nicht hintenherum
    d.zurueck_an_claude.clear()
    assert "nie hinein" in ruft(d, "und da", sieh(d.fotos.parent / "Harmlos"))
    if "/" not in wo:
        assert wo not in ruft(d, "und eins drüber", sieh(d.platte.heim))


def test_nur_auf_seinen_auftrag_und_nur_auf_festen_platten(pc):
    d = pc
    d.platte.netz = {str(d.fotos)}
    assert "im Netz oder auf einem Stick" in ruft(d, "schau da rein", sieh(d.fotos)) and "im Netz" in ruft(d, "und da", sieh("\\\\nas\\ablage"))
    d.platte.netz = set()
    d.werkzeuge.dateien.von_ihm = lambda: False
    assert "nur, wenn der Nutzer selbst" in ruft(d, "schau da rein", sieh(d.fotos)) and "a.pdf" in ruft(d, "und da", sieh("Downloads"))


# -- 3. Ordnen ausserhalb: mit einer Karte ------------------------------------------------------------------------------------------------------------------
PLAN = [{"ordner": "Bilder", "was": ["*.jpg"]}, {"ordner": "Papier", "was": ["*.pdf", "*.txt"]}]


def ordne_mit_karte(d, satz, antwort, **kw):
    d.claude.antworten = [at.antwort(at.ruf("dateien", ort=str(d.fotos), **kw)), at.antwort(at.text("OK"))]
    vorher = len(karten(d))
    d.satz(f"Morph, {satz}", False)
    assert bis(lambda: len(karten(d)) > vorher and d.freigabe.offen) is not False
    karte = karten(d)[-1]
    time.sleep(0.05)
    d.satz(antwort, True)
    bis(lambda: not d.beschaeftigt())
    return karte


def test_ausserhalb_steht_alles_auf_einer_karte_und_rueckgaengig_geht_auch_dort(pc):
    d = pc
    vorher = da.inhalt(d.fotos)
    karte = ordne_mit_karte(d, "bring mal Ordnung in die Fotos auf D", "Ja, ausser die PDFs", ordnen=PLAN, fertig=True)
    s = karte["sammlung"]
    assert s["art"] == "dateien" and s["aktion"] == "verschieben" and sum(len(g["eintraege"]) for g in s["gruppen"]) == 4 and len(s["gruppen"]) == 2
    assert set(da.inhalt(d.fotos)) == {"Bilder/IMG_1.jpg", "Bilder/IMG_2.jpg", "Papier/Notiz.txt", "Vertrag.pdf"}
    assert len({k["sammlung"]["id"] for k in karten(d)}) == 1 and "3 Dateien in 2 Ordner sortiert" in " ".join(d.mund.gesagt)
    neu = Dateien(None, d.platte, Buch(d.werkzeuge.dateien.buch.datei))  # auch nach einem Neustart
    neu.tu(zurueck=True)
    assert da.inhalt(d.fotos) == vorher and da.ordner_in(d.fotos) == set()


def test_ein_programm_das_mitten_darin_liegt_bleibt_wo_es_ist(pc):
    d = pc
    da.fuelle(d.fotos / "Betrachter", {"betrachter.exe": 1, "kern.dll": 1})
    ordne_mit_karte(d, "bring mal Ordnung in die Fotos auf D", "Ja", ordnen=[{"ordner": "Zeug", "was": ["Betrachter", "Notiz.txt"]}])
    assert (d.fotos / "Betrachter" / "kern.dll").exists() and (d.fotos / "Zeug" / "Notiz.txt").exists()


def test_ohne_ja_geschieht_dort_nichts(pc):
    d = pc
    vorher = da.inhalt(d.fotos)
    ordne_mit_karte(d, "bring mal Ordnung in die Fotos auf D", "Nein", ordnen=PLAN)
    assert da.inhalt(d.fotos) == vorher and da.ordner_in(d.fotos) == set()


@pytest.mark.parametrize("wo, dazu", [("Windows/Temp", ()), ("Program Files/Morgen", ()), ("Steam/steamapps/common/Spiel", ()), ("Meins/Werkzeug/daten", ("../werkzeug.exe", "../kern.dll")), ("", ())])
def test_nie_wo_windows_oder_ein_programm_wohnt(pc, wo, dazu):
    """Auch auf D:, wo Windows nicht sagt, was ein Programm ist: An seiner .exe neben einer .dll erkennt er es."""
    d = pc
    ort = d.platte.heim / wo if wo.startswith("Windows") or not wo else d.fotos.parent / wo
    (d.platte.heim / "Windows").mkdir(exist_ok=True)
    da.fuelle(ort, {"a.txt": 1})
    for n in dazu:
        (ort / n).resolve().write_text("x")
    zurueck = ruft(d, "räum da auf", at.ruf("dateien", ort=str(ort), ordnen=[{"ordner": "X", "was": ["*"]}]))
    assert "gehört Windows oder einem Programm" in zurueck and not karten(d) and not (ort / "X").exists()
    assert "a.txt" in ruft(d, "schau wenigstens rein", sieh(ort))  # ansehen schon


# -- Beim Verschieben (24.12.: Der Quellordner legte sich vor den Ordner, in den es ging) ----------------------------------------------------------------
def test_liegt_das_ziel_schon_offen_geht_beim_verschieben_nichts_auf(pc):
    d = pc
    x, da_offen = d.werkzeuge.dateien, [str(d.platte.heim / "Documents")]
    da.fuelle(d.platte.heim / "Documents", {"alt.txt": 1})
    x.zu_sehen = lambda pfade=None: pfade is None or any(p in da_offen for p in pfade)
    ruft(d, "leg das a.pdf aus den Downloads in die Dokumente", sieh("Downloads"), sieh("Downloads", ordnen=[{"in": "Dokumente", "ordner": "", "was": ["a.pdf"]}], fertig=True))
    assert d.gezeigt == [] and (d.platte.heim / "Documents" / "a.pdf").exists()
    assert x.schluss == "Liegt jetzt in «Dokumente»."  # eine einzelne Datei: drei Worte, kein Satz zum Merken
    da_offen.clear()  # irgendein anderer Ordner liegt offen: Beim Ansehen wartet das Aufgehen, beim Bewegen kommt es
    ruft(d, "leg das b.pdf aus den Downloads in die Dokumente", sieh("Downloads"), sieh("Downloads", ordnen=[{"in": "Dokumente", "ordner": "", "was": ["b.pdf"]}], fertig=True))
    assert d.gezeigt == [str(d.platte.heim / "Downloads")]
    ruft(d, "was liegt so in meinen Downloads rum", sieh("Downloads"), sagt="Nichts.")
    assert len(d.gezeigt) == 2  # wer nur wissen will, was dort liegt, sieht es


def test_zu_sehen_ist_ein_ordner_nur_wenn_nichts_davor_liegt(pc):
    from types import SimpleNamespace as N
    d = pc
    f = lambda hwnd, prozess, titel, l, r: w.Fenster(hwnd, titel, prozess, l, 0, r, 800, False)  # noqa: E731
    d.haende.fenster = lambda: [f(1, "notepad.exe", "Notiz", 0, 900), f(2, "explorer.exe", "Fotos", 100, 800), f(3, "explorer.exe", "Texte", 1000, 1800), f(4, "explorer.exe", "Program Manager", 0, 1900)]
    d.w.explorer_pfad = {2: "/D/Fotos", 3: "/D/Texte"}.get
    d.werkzeuge.dokument = N(_neben=lambda name, tue, s: tue())
    assert d.ordner_zu_sehen() and d.ordner_zu_sehen(["/D/Texte"]) and not d.ordner_zu_sehen(["/D/Fotos"])
    d.haende.fenster = lambda: [f(1, "notepad.exe", "Notiz", 0, 900), f(2, "explorer.exe", "Fotos", 100, 800)]
    assert not d.ordner_zu_sehen()
