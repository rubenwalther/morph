"""Sagen, was man will, ohne einen Modus zu kennen: Jede Szene geht den ganzen Weg vom Satz bis zur Antwort. Attrappen sind nur Windows und der Claude-Dienst.
Die Sätze zu den festen Befehlen stehen in saetze.tsv; hier steht, was vom Zusammenhang abhängt."""
import itertools
import json
import re
import threading
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
from morph.brain import api_brain
from morph.common import configuration
from morph.language import no_modes, understanding
from morph.tasks.learned_routines import LearnedRoutines
from morph.language.intents import asks_on, who_acts
from morph.tasks.routine_matching import RepeatedTasks, meant_routines
from morph.tasks.habits import Habits
from morph.desktop.window_tips import PROGRAM_KINDS, tips
from morph.content.documents import DocumentFolder
from morph.safety.gatekeeper import Target
from morph.common.texts import TEXTS, T
from morph.desktop.known_folders import KnownFolders, fits
from test_alltag import antwort, bau, blasen, fertig, karten, sagen  # noqa: F401
from test_alltag import bau as bau_alltag  # noqa: F401  die Vorrichtung unter dem Namen, den test_ein_weg erwartet
from test_ein_weg import Regie, weg, zu_ende  # noqa: F401
from test_folge import Welt, k
from test_pruefung_v7 import bis


@pytest.fixture
def morph(bau, tmp_path):  # noqa: F811
    def neu(**kw):
        d = bau(**kw)
        d.config["ohr"]["weckwoerter"] = ["morph"]
        d.routines = d.tools.features.routines = LearnedRoutines(None)
        d.habits = d.tools.features.habits = Habits(None)
        d.folder = d.tools.features.folder = DocumentFolder(tmp_path / "daten")
        d.config.values["ordner"] = {"wurzeln": [str(tmp_path / "Uni")]}
        d.circles = N(has_any=lambda: False)
        d.tools.features.no_modes = d.no_modes
        return d
    return neu


@pytest.fixture
def uni(tmp_path):
    for fach, seiten in {"Numerik": {"qr.md": "Die QR-Zerlegung zerlegt A in Q und R. Householder spiegelt Vektoren.", "lu.md": "Die LU-Zerlegung mit Pivotisierung."},
                         "Alt/Numerik": {"alt.md": "Alte Serie."}, "Physik": {"dreh.md": "Der Drehimpuls bleibt erhalten."}}.items():
        for name, text in seiten.items():
            p = tmp_path / "Uni" / fach / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf-8")
    return tmp_path / "Uni"


def nachricht(d, i=-1):
    """Der ganze Text, den Claude mit diesem Auftrag bekam."""
    return d.nachrichten[i]


def hoere_mit(d):
    d.nachrichten = []
    stream = d.claude.stream

    def mit(messages, **kw):
        if len(messages) == 1:
            d.nachrichten.append("\n".join(b["text"] for b in messages[0]["content"] if b["type"] == "text"))
        return stream(messages=messages, **kw)
    d.claude.stream = mit
    return d


# -- Warum hast du das gemacht? ------------------------------------------------------------------------------------------------------
def test_warum_sagt_was_er_tat_und_den_satz_dazu_ohne_claude(morph):
    d = morph()
    d.claude.antworten = [at.antwort(at.ruf("fenster", titel="Editor", platz="links")), antwort("OK")]
    sagen(d, "Leg den Editor nach links und mach das andere daneben")
    sagen(d, "Warum hast du das gemacht?")
    assert len(d.claude.auftraege) == 1 and d.voice.said[-1] == "Ich habe Editor nach links gelegt, weil Sie das wollten: «Leg den Editor nach links und mach das andere daneben»."
    sagen(d, "Was hast du gemacht?")
    assert len(d.claude.auftraege) == 1 and d.voice.said[-1].startswith("Ich habe Editor nach links gelegt.")


def test_warum_nennt_claudes_eigenen_grund_wenn_er_einen_schrieb(morph):
    d = morph()
    d.tools.deeds.thought = lambda: "Ich schliesse zuerst den Hinweis, weil er den Knopf verdeckt."
    d.claude.antworten = [at.antwort(at.ruf("left_click", True, coordinate=[5, 5])), antwort("OK")]
    sagen(d, "Such mir Flüge nach Seattle", "Warum hast du da draufgeklickt?")
    assert "auf «Datei» geklickt. Mein Grund dafür: «Ich schliesse zuerst den Hinweis, weil er den Knopf verdeckt»." in d.voice.said[-1]


def test_der_grund_kommt_aus_dem_was_claude_gerade_schreibt():
    """Der Anschluss im Hauptprogramm: SentenceStream sammelt je Antwort, was Claude vor dem Werkzeug schrieb, auf beiden Wegen (hirn, abo)."""
    from morph.brain.sentence_stream import SentenceStream
    from morph.common.deeds import _REASON
    s = SentenceStream(lambda satz: None)
    s.start_task(True)
    s.start_reply()
    s.add_text("Ich lege Word nach links, damit Sie beide sehen.")
    s.on_tool_call()
    assert s.text_so_far() == "Ich lege Word nach links, damit Sie beide sehen." and _REASON.search(s.text_so_far())
    s.start_reply()
    assert s.text_so_far() == ""  # die nächste Antwort hat ihren eigenen Grund, oder keinen
    assert not _REASON.search("Ich schalte das Video um und gehe zu Word.") and _REASON.search("Ich rolle nach unten, um den Knopf zu finden.")


def test_ohne_grund_erfindet_er_keinen(morph):
    d = morph()
    d.tools.deeds.thought = lambda: "Ich klicke auf Datei."  # eine Ansage, kein Grund
    d.claude.antworten = [at.antwort(at.ruf("left_click", True, coordinate=[5, 5])), antwort("OK")]
    sagen(d, "Such mir Flüge nach Seattle", "Warum hast du das gemacht?")
    assert "für Ihren Auftrag «Such mir Flüge nach Seattle»" in d.voice.said[-1] and "nicht festgehalten" in d.voice.said[-1]


def test_hat_er_nur_geredet_oder_etwas_anderes_getan_antwortet_claude(morph):
    d = morph()
    sagen(d, "Erklär mir den Beweis", "Warum hast du das gemacht?")
    assert d.claude.auftraege[-1] == "Warum hast du das gemacht?"
    d.claude.antworten = [at.antwort(at.ruf("oeffne", name="word")), antwort("OK")]
    sagen(d, "Öffne ein Dokument für den Brief", "Warum hast du Excel zugemacht?")
    assert d.claude.auftraege[-1] == "Warum hast du Excel zugemacht?"


def test_was_das_programm_selbst_tat(morph):
    d = morph()
    sagen(d, "Öffne Spotify", "Warum hast du das gemacht?")
    assert d.claude.auftraege == [] and d.voice.said[-1] == "Ich hatte «Öffne Spotify» verstanden und das gleich gemacht."


def test_warum_hat_er_angehalten(morph):
    d = morph()
    d.claude.warte = threading.Event()
    d.take_sentence("Such mir Flüge", True)
    assert bis(lambda: d.claude.auftraege)
    d.take_sentence("Stopp", True)
    d.claude.warte.set()
    fertig(d)
    sagen(d, "Warum hast du aufgehört?")
    assert "Sie sagten Stopp" in d.voice.said[-1] and len(d.claude.auftraege) == 1


def test_warum_mitten_in_der_arbeit_haelt_nichts_an(morph):
    d = morph()
    weiter = threading.Event()
    d.claude.antworten = [at.antwort(at.ruf("oeffne", name="word")), antwort("OK")]
    stream = d.claude.stream
    d.claude.stream = lambda messages, **kw: (weiter.wait(5) if len(messages) > 1 else None, stream(messages=messages, **kw))[1]
    d.take_sentence("Schreib den Brief in Word", True)
    assert bis(lambda: d.tools.deeds.last())
    d.take_sentence("Warum machst du das gerade?", True)
    assert "word geöffnet, weil Sie das wollten" in d.voice.said[-1] and d.is_busy() and not d.everyday.noted
    weiter.set()
    fertig(d)


def test_getippter_text_wird_nie_vorgelesen_und_die_eingabe_bleibt_im_speicher(morph):
    d = morph()
    d.claude.antworten = [at.antwort(at.ruf("type", True, text="Liebe Anna, ich bin krank")), antwort("OK")]
    sagen(d, "Schreib Anna, dass ich nicht komme", "Was hast du gemacht?")
    assert "krank" not in d.voice.said[-1] and "eingetippt" in d.voice.said[-1]
    t = d.tools.deeds.last()
    assert t.data["text"].endswith("krank") and "krank" not in json.dumps(d.log.lines, default=str)


def test_die_eine_stelle_fuer_alle(morph):
    """Plan ("Was machst du gerade?") und Wiederholen ("Nochmal wie vorhin") lesen hier."""
    d = morph()
    taten = d.tools.deeds
    d.claude.antworten = [at.antwort(at.ruf("oeffne", name="word"), at.ruf("key", True, text="ctrl+n")), antwort("OK")]
    sagen(d, "Fang einen Brief an", "Wie spät ist es in Seattle?")
    satz, was = taten.last_task()
    assert satz == "Fang einen Brief an" and [t.name for t in was] == ["oeffne", "key"] and taten.of_task() == [] and taten.last() is None
    assert d.tools.done == [] and len(d.tools.done_before) == 2 and taten.describe(was[0]) == "word geöffnet"
    taten.note_target("button", "chrome.exe")
    d.tools._remember_done("klick", {"was": "Senden", "art": "left_click"}, "")
    assert (taten.last().thing, taten.last().role, taten.last().front) == ("Senden", "button", "chrome.exe")
    d.tools._remember_done("left_click", {}, "OK: edit 'Betreff'")
    assert (taten.last().thing, taten.last().role, taten.last().front) == ("Betreff", "edit", "")


# -- Was Claude bei jedem Satz über Morph weiss -------------------------------------------------------------------------------------------
def test_claude_weiss_was_eingestellt_ist_und_was_eben_geschah_in_hoechstens_zwei_zeilen(morph):
    d = hoere_mit(morph())
    d.claude.antworten = [at.antwort(at.ruf("oeffne", name="word")), antwort("OK")]
    sagen(d, "Fang einen Brief an")
    assert "Eingestellt:" not in nachricht(d) and "Eben getan" not in nachricht(d)  # alles wie vorgegeben: keine Zeile
    d.config.values.setdefault("dauer", {})["immer"] = True
    d.way = "abo"
    for stand, soll in (({"status": "allowed", "unifiedWindows": {"five_hour": {"utilization": 0.4}}}, False), ({"status": "allowed_warning", "unifiedWindows": {"five_hour": {"utilization": 0.3}, "seven_day": {"utilization": 0.91}}}, True)):
        d.subscription_state = stand
        zeilen = d.no_modes.text().split("\n")
        assert len(zeilen) == 2 and "Persistent-Modus an" in zeilen[0] and ("91 %" in zeilen[0] or "91" in zeilen[0]) is soll and zeilen[1] == "Eben getan: word geöffnet."
    d.way, d.config.values["dauer"]["immer"] = "api", False
    sagen(d, "Und jetzt die Anrede")
    assert "Eben getan: word geöffnet." in nachricht(d)


def test_claude_weiss_dass_er_weggeschickt_ist(morph):
    d = morph()
    assert "Eingestellt" not in d.no_modes.text()
    d.tools._way = "weg"
    assert "er hat Sie weggeschickt" in d.no_modes.text()
    d.tools._way = "klein"
    assert "er hat Sie klein gemacht" in d.no_modes.text()


# -- Was kannst du hier? ---------------------------------------------------------------------------------------------------------------------
def test_was_kannst_du_hier_passt_zum_fenster_und_zu_dem_was_er_gelernt_hat(morph, uni):
    d = morph()
    d.hands.vorn = Target("winword.exe", "Physik Bericht.docx - Word")
    sagen(d, "Was kannst du hier?")
    assert d.claude.auftraege == [] and d.voice.said[-1].startswith("In Word zum Beispiel «Verbessere den markierten Absatz»") and d.voice.said[-1].count("«") == 3
    d.routines.store("Bericht abgeben", steps=["In Word als PDF speichern", "hochladen"])
    d.no_modes.documents.remember("Physik", uni / "Physik")
    sagen(d, "Was kannst du hier?")
    assert "«Bericht abgeben wie immer»" in d.voice.said[-1] and "Physik-Unterlagen" in d.voice.said[-1] and d.voice.said[-1].count("«") == 3


def test_unbekanntes_programm_geht_an_claude_ein_gesperrtes_nie(morph):
    d = morph()
    d.hands.vorn = Target("irgendwas.exe", "Irgendwas")
    sagen(d, "Was kannst du hier?")
    assert d.claude.auftraege == ["Was kannst du hier?"]
    d.hands.vorn = Target("chrome.exe", "PostFinance - Google Chrome")
    sagen(d, "Was kannst du hier?")
    assert len(d.claude.auftraege) == 1 and "gesperrt" in d.voice.said[-1]


@pytest.mark.parametrize("sprache", [0, 1])
def test_jeder_vorschlag_laesst_sich_so_sagen(sprache):
    for art in {a[0] for a in PROGRAM_KINDS}:
        name, *liste = TEXTS[f"hier.{art}"][sprache].split("|")
        assert name and len(liste) == 3, art
        for satz in liste:
            assert understanding.understand(satz).kind in ("frei", "ordner", "sofort"), (art, satz)  # ein Auftrag an Claude, oder "Lies diesen Ordner"
    assert tips("chrome.exe", "Eigenwerte - YouTube - Google Chrome")[0] == "YouTube" and tips("explorer.exe", "")[1] == []


# -- Unterlagen --------------------------------------------------------------------------------------------------------------------------------
FRAGE = "Was steht in meinen Numerik-Unterlagen zur QR-Zerlegung?"


def test_beim_ersten_mal_fragt_er_nach_dem_ordner_und_das_ja_kommt_sicher_von_ihm(morph, uni):
    d = hoere_mit(morph())
    sagen(d, FRAGE)
    assert d.claude.auftraege == [] and "Meinen Sie den Ordner «Numerik» in «Uni»?" in d.voice.said[-1] and not d.folder.is_open
    sagen(d, "Morph, ja", taste=False)
    assert d.claude.auftraege == [] and not d.folder.is_open and "auf «Ja» klicken" in d.voice.said[-1]
    sagen(d, "Ja")
    assert d.claude.auftraege == [FRAGE] and d.folder.name == "Numerik"
    t = nachricht(d)
    assert "UNTERLAGEN des Nutzers: Der ganze Ordner 'Numerik'" in t and "=== Datei: qr.md" in t and "Householder" in t and "=== Datei: lu.md" in t  # alles auf einmal: Er antwortet, ohne nachzuschlagen


def test_er_wartet_kurz_bis_alles_gelesen_ist_und_nie_lange(uni):
    """Kam die falsche Datei zuerst, war deren Stelle schon ein Treffer, und die richtige fehlte (unter Last, 22.12.)."""
    from morph.content import documents
    o = DocumentFolder(None, reader=lambda p: (time.sleep(0.15), documents.read(p))[1])
    o.open(uni / "Numerik")
    o.look_up("QR-Zerlegung", 5.0)
    assert o.ahead.index("[qr.md") < o.ahead.index("[lu.md") and o.is_finished
    o = DocumentFolder(None, reader=lambda p: (time.sleep(1.0), documents.read(p))[1])
    o.open(uni / "Numerik")
    t = time.monotonic()
    o.look_up("QR-Zerlegung", 0.1)
    assert time.monotonic() - t < 0.8 and o.ahead == "" and "wird noch gelesen" in o.text()
    o.stop_reading()


def test_danach_genuegt_der_satz_auch_ohne_taste(morph, uni):
    d = hoere_mit(morph())
    sagen(d, FRAGE, "Ja")
    d.folder.close()
    sagen(d, "Morph, was steht in meinen Numerik Unterlagen zur LU Zerlegung", taste=False)
    assert len(d.claude.auftraege) == 2 and "Pivotisierung" in nachricht(d)
    assert not d.everyday.is_locked(understanding.understand("Ordner-Modus Numerik")) and d.everyday.is_locked(understanding.understand("Ordner-Modus Physik"))


def test_er_bleibt_fuer_folgefragen_dabei_und_laesst_von_selbst_los(morph, uni):
    d = hoere_mit(morph())
    sagen(d, FRAGE, "Ja", "Und warum?")
    assert "UNTERLAGEN" in nachricht(d) and "Householder" in nachricht(d)
    sagen(d, "Was macht Householder genau?")
    assert "Householder" in nachricht(d)
    sagen(d, "Schreib Tim, dass ich später komme")
    assert "UNTERLAGEN" not in nachricht(d) and "qr.md" not in nachricht(d) and d.folder.is_open  # ein Auftrag dazwischen erfährt nichts davon
    sagen(d, "Was ist die LU-Zerlegung?")
    assert "Pivotisierung" in nachricht(d)
    sagen(d, "Such mir Flüge nach Seattle", "Bestell mir eine Pizza", "Wie wird das Wetter morgen?")
    assert not d.folder.is_open and "UNTERLAGEN" not in nachricht(d)
    assert not any("Modus" in g or "ausschalten" in g for g in d.voice.said)


def test_wer_ordner_modus_sagt_bekommt_ihn_wie_immer(morph, uni):
    d = hoere_mit(morph())
    d._folder_command("an", "Physik")
    sagen(d, "Such mir Flüge nach Seattle", "Bestell mir eine Pizza", "Wie wird das Wetter?", "Und morgen?")
    assert d.folder.is_open and "UNTERLAGEN" in nachricht(d) and d.no_modes.documents.known("Physik")
    d._folder_command("aus", "")
    d.no_modes.documents.remember("Numerik", uni / "Alt" / "Numerik")
    d._folder_command("an", "Numerik")  # ohne Taste geht nur der bestätigte, nie ein gleichnamiger, der näher liegt
    assert d.folder.path == uni / "Alt" / "Numerik"
    d._folder_command("aus", "")
    sagen(d, "Was ist der Drehimpuls?")
    assert "UNTERLAGEN" not in nachricht(d)


def test_lade_den_ganzen_ordner_und_danach_steht_er_bei_jeder_frage_dabei(morph, uni):
    d = hoere_mit(morph())
    d.hands.open = []
    sagen(d, "Lade den ganzen Ordner")
    bis(lambda: d.voice.said)
    assert "Welchen Ordner" in d.voice.said[-1] and not d.folder.is_open and d.claude.auftraege == []  # nichts offen, keiner bekannt: Er fragt
    sagen(d, "Lade den ganzen Ordner Physik")
    bis(lambda: d.folder.is_complete)
    bis(lambda: any("ganz im Kopf: 1 Dateien, 1 Seiten" in b for b in blasen(d)))
    sagen(d, "Was ist der Drehimpuls?", "Was muss ich bis Freitag abgeben?")
    erste, zweite = (n.split("UNTERLAGEN des Nutzers")[0].split("Zeit:")[0] for n in d.nachrichten)
    assert "Der Drehimpuls bleibt erhalten." in erste and erste == zweite  # vor allem anderen, Zeichen für Zeichen gleich
    sagen(d, "Öffne Spotify", "Schreib Tim, dass ich später komme", "Schick Tim den Ordner")
    assert not any("Drehimpuls bleibt" in n for n in d.nachrichten[2:]) and len(d.nachrichten) == 4  # Spotify öffnet er selbst and d.ordner.an_ist
    sagen(d, "Fass mir den Ordner zusammen")
    assert "Drehimpuls bleibt" in nachricht(d)


def explorer_zeigt(d, pfad, vorn=True):
    fenster = N(process="explorer.exe", title=pfad.name + " \u2013 Explorer", hwnd=77)
    d.hands.open = [fenster] if vorn else [N(process="notepad.exe", title="Unbenannt - Editor", hwnd=5), fenster]
    d.hands.vorn = Target("explorer.exe", fenster.title) if vorn else Target("notepad.exe", "Unbenannt - Editor")
    d.windows = N(explorer_path=lambda hwnd: str(pfad) if hwnd == 77 else "")


def test_ohne_namen_gilt_der_im_explorer_oder_der_schon_offen_ist(morph, uni, monkeypatch):
    from morph.content import documents
    monkeypatch.setattr(documents, "NEVER_ROOTS", set())
    d = hoere_mit(morph())
    explorer_zeigt(d, uni / "Physik")
    sagen(d, "Load the whole folder")
    bis(lambda: d.folder.name == "Physik")
    explorer_zeigt(d, uni / "Numerik", vorn=False)
    assert d.no_modes.folder_meant() == uni / "Physik" and d.no_modes.folder_meant(this_one=True) == str(uni / "Numerik")
    explorer_zeigt(d, uni / "Numerik")
    assert d.no_modes.folder_meant() == str(uni / "Numerik")


def test_ohne_taste_laedt_er_nur_was_schon_einmal_bestaetigt_war(morph, uni):
    d = hoere_mit(morph())
    explorer_zeigt(d, uni / "Physik")
    sagen(d, "Morph, lade den ganzen Ordner", taste=False)
    assert not d.folder.is_open and "Soll ich das tun?" in d.voice.said[-1] and karten(d)
    d.no_modes.documents.remember("Physik", uni / "Physik")
    assert d.no_modes.is_released("") and not d.no_modes.is_released("Numerik")
    explorer_zeigt(d, uni / "Numerik")
    assert not d.no_modes.is_released("") and not d.no_modes.is_released("", this_one=True)


def test_auf_dem_api_weg_steht_er_vorne_mit_eigener_marke(morph, uni):
    d = morph()
    inhalte, stream = [], d.claude.stream
    d.claude.stream = lambda messages, **kw: (inhalte.append(messages[0]["content"]), stream(messages=messages, **kw))[1]
    d._folder_command("an", "Physik")
    bis(lambda: d.folder.is_complete)
    sagen(d, "Was ist der Drehimpuls?")
    vorne, *_, text = inhalte[0]
    assert vorne["cache_control"] == {"type": "ephemeral"} and "Drehimpuls bleibt" in vorne["text"] and inhalte[0][1]["type"] == "image" and text["text"].endswith("Auftrag: Was ist der Drehimpuls?")


def test_ein_nein_fragt_nach_dem_naechsten_und_mit_namen_nach_diesem(morph, uni):
    d = morph()
    sagen(d, FRAGE, "Nein")
    erste, zweite = (g for g in d.voice.said if g.startswith("Meinen Sie"))
    assert "in «Uni»" in erste and "in «Alt»" in zweite
    sagen(d, "Nein")
    assert "Wo liegt er ungefähr?" in d.voice.said[-1] and d.claude.auftraege == []
    sagen(d, FRAGE, "Nein, ich meinte Physik")
    assert "Ordner «Physik»" in d.voice.said[-1]


def test_ohne_passenden_ordner_bleibt_es_ein_gewoehnlicher_auftrag(morph, uni):
    d = hoere_mit(morph())
    sagen(d, "Was steht in den Unterlagen vom Zahnarzt?")
    assert d.claude.auftraege == ["Was steht in den Unterlagen vom Zahnarzt?"]
    sagen(d, "Was steht in meinen Chemie-Unterlagen zu Säuren?")
    assert len(d.claude.auftraege) == 2 and "Einen Ordner 'Chemie' fand das Programm nicht" in nachricht(d)
    sagen(d, "Und jetzt?")
    assert "fand das Programm nicht" not in nachricht(d)


def test_erklaer_mir_das_mit_meinem_skript(morph, uni):
    d = hoere_mit(morph())
    sagen(d, "Erklär mir das mit meinem Skript")
    assert d.claude.auftraege == [] and "Zu welchem Fach?" in d.voice.said[-1]
    sagen(d, "Numerik")
    assert "Meinen Sie den Ordner «Numerik»" in d.voice.said[-1]
    sagen(d, "Ja")
    assert d.claude.auftraege == ["Erklär mir das mit meinem Skript"] and d.folder.name == "Numerik"
    d.folder.close()
    sagen(d, "Erklär mir das mit meinem Skript")  # er kennt nur eines
    assert len(d.claude.auftraege) == 2 and d.folder.name == "Numerik"
    d.folder.close()
    d.no_modes.documents.remember("Physik", uni / "Physik")
    sagen(d, "Erklär mir das mit meinem Skript")
    assert "Welche Unterlagen, «" in d.voice.said[-1]
    sagen(d, "Physik")
    assert d.folder.name == "Physik" and len(d.claude.auftraege) == 3


def test_liegt_das_skript_offen_da_sieht_claude_hin_und_eine_andere_antwort_ist_ein_auftrag(morph, uni):
    d = morph()
    d.hands.vorn = Target("acrobat.exe", "Kapitel 3.pdf - Adobe Acrobat")
    sagen(d, "Erklär mir das mit meinem Skript")
    assert d.claude.auftraege == ["Erklär mir das mit meinem Skript"]
    d.hands.vorn = Target("spotify.exe", "Spotify")
    sagen(d, "Erklär mir das mit meinem Skript", "Schreib Tim eine Mail")
    assert d.claude.auftraege[-1] == "Schreib Tim eine Mail"


def test_lern_mit_meinen_unterlagen_antwortet_sofort(morph, uni):
    d = morph()
    d.no_modes.documents.remember("Physik", uni / "Physik")
    sagen(d, "Lern mit meinen Unterlagen zu Physik")
    assert d.claude.auftraege == [] and d.voice.said[-1] == "Ich habe «Physik» zur Hand. Womit fangen wir an?" and d.folder.is_open


def test_stopp_beim_suchen_und_ein_chat_gibt_nie_einen_ordner_frei(morph, uni):
    d = morph()
    d.chat.task_from_chat = True
    assert d.no_modes.answer(understanding.understand(FRAGE)) is False and not d.folder.is_open and d.everyday.offer is None


def test_ein_getrenntes_netzlaufwerk_haelt_nichts_auf(morph, uni, monkeypatch):
    """Befund der Gegenprüfung: is_dir() auf einem getrennten Laufwerk dauert unter Windows bis zu einer Minute, und die Sperre war dabei zu."""
    in_order = itertools.count(1_795_000_000).__next__  # two calls may fall into one clock step
    u, echt, gefragt = KnownFolders(now=in_order), type(uni).is_dir, []
    weg = uni.parent / "Netz" / "Chemie"

    def langsam(p, *a, **kw):
        gefragt.append(p)
        if "Netz" in p.parts:
            time.sleep(4)
            return False
        return echt(p, *a, **kw)
    monkeypatch.setattr(type(uni), "is_dir", langsam)
    u.remember("Chemie", weg)
    u.remember("Physik", uni / "Physik")
    t = time.monotonic()
    assert u.names() == ["Physik", "Chemie"] and u.known("Chemie") == weg and u.from_title("Chemie Serie 3.pdf") == weg and not gefragt  # Nachsehen im Speicher fragt nie die Platte
    assert u.is_reachable(uni / "Physik") is True and u.is_reachable(uni / "Fehlt") is False and u.is_reachable(weg, 0.2) is None
    assert u.is_reachable(weg, 0.2) is None and gefragt.count(weg) == 1  # solange die erste Frage hängt, stellt er keine zweite
    faden = threading.Thread(target=lambda: u.is_reachable(weg.parent, 3.0), daemon=True)
    faden.start()
    time.sleep(0.05)
    u.remember("Numerik", uni / "Numerik")
    assert u.known("Numerik") and time.monotonic() - t < 1.5  # die Sperre ist dabei frei
    d = hoere_mit(morph())
    d.no_modes.documents = u
    t = time.monotonic()
    sagen(d, "Was steht in meinen Chemie-Unterlagen zu Säuren?")
    assert time.monotonic() - t < 3 and "antwortet gerade nicht" in nachricht(d) and not d.folder.is_open and u.known("Chemie")


def test_viele_faeden_zugleich(uni):
    u, fehler = KnownFolders(), []

    def los(n):
        try:
            for i in range(150):
                u.remember(f"Fach {n} {i}", uni / f"F{n}{i}")
                u.names(), u.known(f"Fach {n} {i}"), u.from_title("Fach"), u.knows_folder(uni), u.forget(f"Fach {n} {i}"), u.lets_go("Such Flüge", False), u.used("x")
        except Exception as e:
            fehler.append(repr(e))
    faeden = [threading.Thread(target=los, args=(n,)) for n in range(6)]
    [f.start() for f in faeden], [f.join() for f in faeden]
    assert not fehler


def test_ein_verschwundener_ordner_wird_neu_gesucht_nie_ein_anderer_ungefragt(morph, uni):
    d = morph()
    d.no_modes.documents.remember("Physik", uni / "Alt" / "Physik")  # gibt es nicht mehr
    d._folder_command("an", "Physik")
    assert not d.folder.is_open and "finde ich nicht" in d.voice.said[-1]  # ohne Taste durfte er nur den bestätigten
    sagen(d, "Was steht in meinen Physik-Unterlagen zum Drehimpuls?")
    assert "Meinen Sie den Ordner «Physik» in «Uni»?" in d.voice.said[-1] and not d.folder.is_open


CODE, PDF = Target("Code.exe", "sortieren.py - uebung - Visual Studio Code"), Target("chrome.exe", "Kursportal - Google Chrome")


@pytest.mark.parametrize("fenster, satz", [
    (CODE, "Warum ist im Skript ein Fehler?"), (CODE, "Was macht mein Skript in Zeile 12?"), (CODE, "Was ist in meinem Skript falsch?"), (CODE, "Erklär mir die Funktion in meinem Script"), (Target("WindowsTerminal.exe", "pwsh"), "Warum bricht es in meinem Skript ab?"),
    (PDF, "Was macht die Funktion im Python-Skript?"), (PDF, "Warum ist im Skript ein Fehler?"), (PDF, "Such in Outlook Unterlagen von der Bank"), (PDF, "What does the loop in the script do?"), (PDF, "Was steht in den Unterlagen vom Zahnarzt?"),
    (PDF, "Was ist in meinem Python Skript falsch?"), (PDF, "Finde den Fehler in meinem Bash Script")])
def test_ein_programm_ist_kein_vorlesungsskript(morph, uni, monkeypatch, fenster, satz):
    """Befund der Gegenprüfung: Für einen Informatikstudenten heisst "Skript" beides. Das Fenster vorn und die Wörter entscheiden, und gesucht wird dann nichts."""
    d = morph()
    d.no_modes.documents.remember("Physik", uni / "Physik")
    monkeypatch.setattr(d.no_modes, "_search", lambda name: pytest.fail(f"sucht auf der Platte nach {name}"))
    d.hands.vorn = fenster
    sagen(d, satz)
    assert d.claude.auftraege == [satz] and not d.folder.is_open and d.everyday.offer is None


@pytest.mark.parametrize("fenster, satz", [
    (CODE, "Was steht im Vorlesungsskript zum Drehimpuls?"), (CODE, "Was steht in meinem Skript im Kapitel 3 zum Drehimpuls?"), (CODE, "Was steht in meinen Physik-Unterlagen zum Drehimpuls?"), (PDF, "Was steht in meinem Skript zum Drehimpuls?"),
    (PDF, "Was steht in den Unterlagen zu Physik?"), (PDF, "Erklär mir das mit dem Skript aus der Vorlesung Physik")])
def test_mit_vorlesung_kapitel_oder_fach_sind_es_die_unterlagen(morph, uni, fenster, satz):
    d = morph()
    d.no_modes.documents.remember("Physik", uni / "Physik")
    d.hands.vorn = fenster
    sagen(d, satz)
    assert d.folder.is_open and d.folder.name == "Physik" and d.claude.auftraege == [satz]


def test_mit_offenem_ordner_meint_das_skript_ihn_aber_nicht_vor_dem_editor(morph, uni):
    d = hoere_mit(morph())
    d.no_modes.documents.remember("Physik", uni / "Physik")
    sagen(d, "Was steht in meinen Physik-Unterlagen zum Drehimpuls?", "Was steht im Skript dazu?")
    assert "UNTERLAGEN" in nachricht(d)
    d.hands.vorn = CODE
    sagen(d, "Warum ist im Skript ein Fehler?")
    assert "UNTERLAGEN" not in nachricht(d)


def test_vergessen_heisst_wieder_fragen(morph, uni, tmp_path):
    u = KnownFolders(tmp_path / "unterlagen.json")
    u.remember("Numerik", uni / "Numerik")
    neu = KnownFolders(tmp_path / "unterlagen.json")
    assert neu.known("nume rik") is None and neu.known("Numerik") == uni / "Numerik" and neu.forget("Numerik") == "Numerik" and KnownFolders(tmp_path / "unterlagen.json").known("Numerik") is None
    (tmp_path / "unterlagen.json").write_text("kaputt", encoding="utf-8")
    assert KnownFolders(tmp_path / "unterlagen.json").entries == []
    d = morph()
    d.no_modes.documents.remember("Numerik", uni / "Numerik")
    d.take_sentence("Vergiss den Ordner Numerik", True)
    assert bis(lambda: any("vergessen" in g for g in d.voice.said)) and d.no_modes.documents.known("Numerik") is None


def test_das_hauptwort_des_fachs_gehoert_dazu_ein_allerweltswort_neben_fremdem_nicht():
    o, u = DocumentFolder(None), KnownFolders()
    o._add_pages("skript.md", ["Die Matrix und ihre Seite morgen"] * 20)
    assert u.belongs("Was ist eine Matrix?", o) and not u.belongs("Wie wird das Wetter morgen in Bern?", o) and not u.belongs("Mach die Matrix zu", o)


def test_nur_wirklich_gleiche_namen(uni):
    assert fits("Numerik", uni / "Numerik") and fits("Nume rik", uni / "Numerik") and fits("Analysis zwei", uni / "Analysis II") and not fits("Zahnarzt", uni / "Zahnrad") and not fits("Chemie", uni / "Physik")


@pytest.mark.parametrize("satz, wie", [("Und warum?", "anschluss"), ("Noch ein Beispiel", "anschluss"), ("Was ist ein Eigenwert?", "frage"), ("Erklär mir den Beweis", "frage"), ("Can you explain that again", "frage"),
                                       ("Schreib Tim eine Mail", ""), ("Öffne Spotify", ""), ("Bestell eine Pizza", ""), ("Ja", "")])
def test_gehoert_der_satz_noch_dazu(satz, wie):
    assert asks_on(satz) == wie


# -- Abläufe am Sinn -----------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def gelernt():
    a = LearnedRoutines(None)
    a.store("Vorlesung ablegen", purpose="die Folien der Vorlesung im Ordner des Fachs speichern", steps=["Kursportal öffnen", "Folien herunterladen", "in den Ordner verschieben", "umbenennen"])
    a.store("Rechnung ablegen", purpose="Rechnungen aus der Mail in den Ordner Steuern", steps=["Outlook öffnen", "Anhang speichern"])
    a.store("Rechnung schicken", purpose="Kunden die Rechnung mailen", steps=["Word öffnen", "als PDF mailen"])
    a.store("Wochenbericht schreiben", steps=["Word öffnen", "Text"])
    a.store("file an expense", steps=["open outlook", "save the attachment"])
    return a


V, R, S, W, F = "vorlesung ablegen", "rechnung ablegen", "rechnung schicken", "wochenbericht schreiben", "file an expense"


@pytest.mark.parametrize("satz, soll", [
    ("Leg die Vorlesung ab wie immer", [V]), ("Leg bitte die Vorlesung von heute ab, wie immer", [V]), ("Lege Vorlesungen ab wie immer", [V]), ("Die Vorlesung wie immer bitte", [V]), ("Und jetzt noch die Vorlesung wie immer", [V]),
    ("Mach die Vorlesung wie üblich", [V]), ("Kannst du die Vorlesung ablegen", [V]), ("Vorlesung ablegen", [V]), ("Leg die Rechnung ab", [R]), ("Die Rechnung ablegen wie immer", [R]), ("Leg die Rechnung für Oktober ab", []), ("Die Rechnung vom Zahnarzt ablegen wie immer", []),
    ("Schick die Rechnung wie sonst auch", [S]), ("Schreib den Wochenbericht", [W]), ("Schreib den Wochenbericht wie letztes Mal", [W]), ("File the expense like always", [F]), ("File the expense as usual please", [F]),
    ("Mach das wie letztes Mal mit der Rechnung", [R, S]), ("Mach die Rechnung wie immer", [R, S]),
    ("Die Vorlesung war wie immer langweilig", []), ("Ist die Vorlesung wie letztes Mal im Audimax", []), ("Schreib Tim, er soll die Rechnung ablegen", []), ("Schreib Tim wie immer eine kurze Mail wegen der Rechnung", []),
    ("Leg das Buch ab wie immer", []), ("Such die Rechnung vom Oktober", []), ("Öffne die Rechnung wie letztes Mal", []), ("Wie lege ich eine Rechnung ab", []), ("Ich muss noch die Rechnung ablegen", []), ("Leg die Rechnung nicht ab", []),
    ("Erklär mir die Vorlesung wie immer mit einem Beispiel", []), ("Mach Musik an wie immer", []), ("Mach es wie immer", []), ("Mach das wie letztes Mal", []), ("Leg die Folien links hin wie immer", []), ("Schliess die Vorlesung", []),
    ("Zeig mir die Vorlesung wie letztes Mal", []), ("Play the usual playlist", []), ("Stell die Vorlesung links und die Rechnung rechts", []), ("Druck die Rechnung aus", []), ("Lösch die Rechnung wie letztes Mal", []),
    ("Leg die Vorlesung ab wie immer?", []), ("Send the file as usual", [])])
def test_ein_ablauf_am_sinn(gelernt, satz, soll):
    assert sorted(a["name"] for a in meant_routines(gelernt.entries.values(), satz)) == sorted(soll)


@pytest.mark.parametrize("satz", [
    "Mach meine Mails auf wie immer", "Mach meine alten Mails auf wie immer", "Mach die Mails wie immer", "Öffne die alten Mails wie immer", "Mach die alten Mails wie immer", "Schau die alten Mails durch wie immer",
    "Schick den Wochenbericht an Lea zur Kontrolle", "Schick den Wochenbericht wie immer an Lea", "Schick mir den Wochenbericht vom letzten Jahr", "Schick 3 Wochenberichte", "Druck den Wochenbericht wie immer",
    "Mach den Wochenbericht auf wie immer", "Leg die Rechnung hin wie immer", "Leg die Rechnung auf den Drucker wie immer", "Leg die Rechnung ab und schick sie Tim", "Leg alle Rechnungen ab", "Leg die Rechnung vom Zahnarzt ab",
    "Lösch die Rechnung wie immer", "Mach die Rechnung zu wie immer", "Open the old mails as usual"])
def test_sagt_der_satz_mehr_oder_anderes_startet_kein_ablauf(satz):
    """Befund der Gegenprüfung: "Mach meine Mails auf wie immer" startete "Alte Mails löschen", und "an Lea zur Kontrolle" ging unter."""
    a = LearnedRoutines(None)
    a.store("Alte Mails löschen", purpose="Mails vom letzten Monat in den Papierkorb", steps=["Outlook öffnen", "Mails auswählen", "löschen"])
    a.store("Wochenbericht schicken", purpose="jeden Freitag an die Chefin", steps=["Word öffnen", "als PDF mailen"])
    a.store("Rechnung ablegen", steps=["Outlook öffnen", "Anhang speichern"])
    assert meant_routines(a.entries.values(), satz) == []


def test_was_der_ablauf_kennt_darf_im_satz_stehen():
    a = LearnedRoutines(None)
    a.store("Rechnung ablegen", purpose="Rechnungen der Firma Swisscom", steps=["Outlook öffnen", "in den Ordner Steuern"], details=["Monat"])
    for satz in ("Leg die Rechnung für Oktober ab", "Leg die Rechnung von Swisscom ab wie immer", "Leg die Rechnung in den Ordner Steuern ab wie immer", "Führ die Rechnung aus wie immer", "Leg die Rechnung vom letzten Monat ab wie immer"):
        assert [x["name"] for x in meant_routines(a.entries.values(), satz)] == ["rechnung ablegen"], satz
    a.store("Alte Mails löschen", steps=["Outlook öffnen", "löschen"])
    for satz in ("Lösch die alten Mails wie immer", "Alte Mails löschen", "Lösch alte Mails"):
        assert [x["name"] for x in meant_routines(a.entries.values(), satz)] == ["alte mails löschen"], satz


def test_ein_name_aus_einem_wort_braucht_ein_wort_dazu():
    a = LearnedRoutines(None)
    a.store("Backup", steps=["Explorer öffnen"])
    a.store("Wochenbericht schicken", steps=["Word öffnen"])
    for satz in ("Mach ein Backup", "Starte das Backup", "Backup wie immer"):
        assert [x["name"] for x in meant_routines(a.entries.values(), satz)] == ["backup"], satz
    for satz in ("Backup", "Öffne das Backup", "Mach das Backup auf", "Mach ein Backup von Fotos", "Schick mir den Wochenbericht wie immer", "Mach den Wochenbericht wie immer"):  # "Backup" kann eine Antwort sein, und Senden braucht sein Wort
        assert meant_routines(a.entries.values(), satz) == [], satz
    assert meant_routines(a.entries.values(), "Schick den Wochenbericht wie immer")


def test_claude_erfaehrt_dass_es_den_ablauf_gibt_und_was_der_satz_dazu_sagt(morph):
    d = hoere_mit(morph())
    d.routines.store("Wochenbericht schicken", purpose="jeden Freitag an die Chefin", steps=["Word öffnen", "als PDF mailen"])
    sagen(d, "Schick den Wochenbericht an Lea zur Kontrolle")
    assert d.claude.auftraege == ["Schick den Wochenbericht an Lea zur Kontrolle"] and d.routines.entries["wochenbericht schicken"]["gelaufen"] == 0
    assert "Den Ablauf 'Wochenbericht schicken' hat das Programm nicht gestartet" in nachricht(d) and "lea" in nachricht(d).split("nicht gestartet")[1].lower()
    sagen(d, "Wie wird das Wetter?")
    assert "nicht gestartet" not in nachricht(d)


def test_wie_immer_startet_den_ablauf_mit_plan_und_taste(morph, gelernt):
    d = hoere_mit(morph())
    d.routines = d.tools.features.routines = gelernt
    d.claude.antworten = [antwort("Ich lege die Folien ab.")]
    sagen(d, "Leg die Vorlesung ab wie immer")
    assert d.voice.said[0] == "Vorlesung ablegen, 4 Schritte." and "nichts ausführen" in nachricht(d) and "Dazu sagt der Nutzer: Leg die Vorlesung ab wie immer" in nachricht(d) and d.plan is not None
    sagen(d, "Morph, mach", taste=False)
    assert gelernt.entries[V]["gelaufen"] == 0
    sagen(d, "Mach")
    assert gelernt.entries[V]["gelaufen"] == 1 and "1. Kursportal öffnen" in nachricht(d)


def test_passen_zwei_fragt_er_kurz(morph, gelernt):
    d = hoere_mit(morph())
    d.routines = d.tools.features.routines = gelernt
    sagen(d, "Mach das wie letztes Mal mit der Rechnung")
    assert d.claude.auftraege == [] and "Welchen Ablauf, «Rechnung ablegen» oder «Rechnung schicken»?" in d.voice.said[-1]
    sagen(d, "Ablegen")
    assert "Rechnung ablegen, 2 Schritte." in d.voice.said and "'Rechnung ablegen'" in nachricht(d)
    sagen(d, "Mach das wie letztes Mal mit der Rechnung", "Die zweite")
    assert "Rechnung schicken, 2 Schritte." in d.voice.said
    sagen(d, "Mach das wie letztes Mal mit der Rechnung", "Öffne Spotify")
    assert d.apps.auf == ["spotify"]


SCHRITTE = [at.ruf("oeffne", name="word"), at.ruf("left_click", True, coordinate=[5, 5]), at.ruf("key", True, text="ctrl+s")]


def zweimal(d, eins="Hol die Serie vom Kursportal und leg sie zu Analysis", zwei="Hol die Serie von heute vom Kursportal und leg sie zu Analysis"):
    for satz in (eins, zwei):
        d.claude.antworten = [at.antwort(*SCHRITTE), antwort("Liegt dort.")]
        sagen(d, satz)
    return d


def test_zweimal_gut_gelaufen_bietet_er_einmal_an(morph):
    d = hoere_mit(zweimal(morph()))
    assert sum("Soll ich mir den Weg merken" in g for g in d.voice.said) == 1 and "Sprechtaste" not in d.voice.said[-1] and karten(d)
    sagen(d, "Ja")
    assert "als Ablauf (name:" in nachricht(d) and "Hol die Serie von heute" in nachricht(d) and "oeffne(name: word)" in nachricht(d)


def test_faellt_die_frage_aus_kommt_sie_beim_naechsten_mal(morph):
    d = hoere_mit(morph())
    d._in_a_game = True
    zweimal(d)
    assert not any("Soll ich mir den Weg merken" in g for g in d.voice.said)
    d._in_a_game = False
    zweimal(d, eins="Hol die Serie von gestern vom Kursportal und leg sie zu Analysis")
    assert sum("Soll ich mir den Weg merken" in g for g in d.voice.said) == 1


def test_ein_nein_gilt_und_gefragt_wird_nur_einmal(morph):
    d = zweimal(morph())
    n = len(d.claude.auftraege)
    sagen(d, "Nein")
    assert len(d.claude.auftraege) == n
    zweimal(d)
    assert sum("Soll ich mir den Weg merken" in g for g in d.voice.said) == 1


def test_nach_einer_korrektur_zaehlt_es_nicht_und_verschiedenes_nie(morph, tmp_path):
    d = morph()
    d.claude.antworten = [at.antwort(*SCHRITTE), antwort("Liegt dort.")]
    sagen(d, "Hol die Serie vom Kursportal und leg sie zu Analysis", "Nein, ich meinte die von Physik")
    d.claude.antworten = [at.antwort(*SCHRITTE), antwort("Liegt dort.")]
    sagen(d, "Hol die Serie vom Kursportal und leg sie zu Analysis")
    assert not any("merken" in g for g in d.voice.said)
    w = RepeatedTasks(tmp_path / "w.json")
    folge = ["oeffne(name: word) OK", "left_click() OK: button 'Neu'", "key(text: ctrl+s) OK"]
    assert not w.succeeded("Schreib einen Brief an Oma", folge) and not w.succeeded("Bestell zwei Bücher bei Orell", folge) and not w.succeeded("Schreib einen Brief an Oma", folge[:2])
    assert RepeatedTasks(tmp_path / "w.json").succeeded("Schreib einen Brief an Oma", folge) and "oma" not in (tmp_path / "w.json").read_text().lower()


# -- Wer handelt ----------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, soll", [
    *[(s, "zeigen") for s in ("Lass mich das machen, zeig nur", "lass mich das machen zeig mir nur wie", "Zeig nur", "Nicht klicken, nur zeigen", "Let me do it, just show me")],
    *[(s, "tun") for s in ("Nein, mach du das", "Nein mach du das", "Nee mach du das bitte", "Mach du das", "Mach das für mich", "Do it for me")],
    *[(s, "") for s in ("Wo ändere ich die Auflösung?", "Wie geht das?", "Zeig mir, wie das geht", "Wo sind die Optionen beschrieben?", "Wo ist die Funktion parse definiert?", "Wie stelle ich die Formel nach x um?", "Wie schalte ich die Tafel aus?",
                        "Where do I change the resolution?", "Walk me through the setup", "Stell mir das als Diagramm dar", "Stell die Auflösung um", "Wie funktioniert ein Motor", "Such mir Flüge", "Mach das nicht")]])
def test_nur_was_er_ueber_die_haende_sagt_entscheidet_das_programm(satz, soll):
    """Alles andere versteht Claude: Eine Frage mit "wo" oder "wie" kann einen Satz, eine Marke oder eine Führung brauchen."""
    assert who_acts(satz) == soll


def test_beide_wege_sagen_es_claude(tmp_path):
    """Auf dem Abo-Weg baut subscription_brain.py die Nachricht, auf dem API-Weg api_brain.py: Beide nehmen es aus toolbox.knowledge_text."""
    from morph.brain.subscription_brain import SubscriptionBrain
    from test_abo import bau as werkzeuge
    w = werkzeuge()
    a = SubscriptionBrain(w, configuration.read(), w.log, tmp_path, service=N(name="dirigent", close=lambda: None))
    w.guide.wanted = "zeigen"
    assert "Nur zeigen, mit `fuehre`" in a._prompt("Wo ändere ich die Auflösung?")
    w.guide.wanted = ""
    assert "Zeigen oder tun" not in a._prompt("Such mir Flüge")


def test_bei_einer_frage_mit_wo_entscheidet_claude_selbst(morph):
    """Er darf klicken, zeigen oder nur antworten. Erst wenn er führt, oder der Nutzer es selbst tun will, bleiben die Hände still."""
    d = hoere_mit(morph())
    d.claude.antworten = [at.antwort(at.ruf("left_click", True, coordinate=[5, 5])), antwort("OK")]
    sagen(d, "Wo ändere ich die Auflösung?")
    assert d.hands.taten() and "Zeigen oder tun" not in nachricht(d)
    davor = len(d.hands.taten())
    d.claude.antworten = [at.antwort(at.ruf("left_click", True, coordinate=[5, 5])), antwort("Oben rechts.")]
    sagen(d, "Lass mich das machen, zeig nur")
    assert len(d.hands.taten()) == davor and "macht der Nutzer alles selbst" in d.claude.zurueck and "Nur zeigen, mit `fuehre`" in nachricht(d)
    sagen(d, "Was ist 3 mal 4 in Worten")
    assert "Zeigen oder tun" not in nachricht(d)


def gefuehrt(d, *danach):
    d.tools.new_image()
    d.claude.antworten = [at.antwort(at.ruf("fuehre", satz="Hier auf Anzeige", x=100, y=50, x2=160, y2=80)), *danach]
    d.take_sentence("Wo ändere ich die Auflösung?", True)
    assert bis(lambda: d.tools.guide.is_waiting)
    return d


@pytest.mark.parametrize("satz", ["Nein, mach du das", "Nein mach du das"])
def test_mach_du_das_macht_genau_diesen_schritt_sofort_und_beginnt_nicht_von_vorn(morph, satz):
    d = gefuehrt(morph(), at.antwort(at.ruf("key", True, text="Return")), antwort("Ist umgestellt."))
    d.take_sentence(satz, True)
    fertig(d)
    assert sum(t[0] == "left_click" for t in d.hands.taten()) == 1
    assert d.claude.auftraege == ["Wo ändere ich die Auflösung?"] and any(t[0] == "taste" for t in d.hands.taten()) and d.voice.said[-1] == "Ist umgestellt."


@pytest.mark.parametrize("satz", ["Ach, erledige das bitte einfach", "Ich krieg das nicht hin", "Puh, das ist mir zu mühsam"])
def test_mitten_im_fuehren_versteht_claude_ob_er_uebernehmen_soll(morph, satz):
    """Kein bestimmter Satz: Was der Nutzer direkt zu ihm sagt, gibt Claude die Wahl. Handelt er, ist die Führung vorbei."""
    d = gefuehrt(morph(), at.antwort(at.ruf("left_click", True, coordinate=[5, 5])), antwort("Ist umgestellt."))
    assert not d.hands.taten()
    d.take_sentence(satz, True)
    fertig(d)
    f = d.tools.guide
    assert sum(t[0] == "left_click" for t in d.hands.taten()) == 1 and not f.is_on and not f.only_shows and d.voice.said[-1] == "Ist umgestellt."


def test_ohne_ein_wort_von_ihm_und_nach_dem_naechsten_schritt_bleiben_die_haende_still(morph):
    d = gefuehrt(morph(), at.antwort(at.ruf("fuehre", satz="Hier auf Anzeige", x=100, y=50, x2=160, y2=80)), at.antwort(at.ruf("left_click", True, coordinate=[5, 5])), antwort("Gut."))
    d.take_sentence("Welcher von beiden denn?", True)  # Claude antwortet mit dem nächsten Schritt: Ab da gilt die Sperre wieder
    assert bis(lambda: "Will er, dass Sie es tun" in d.claude.zurueck and d.tools.guide.is_waiting)
    d.take_sentence("Weiter", True)
    fertig(d)
    assert not d.hands.taten() and "macht der Nutzer alles selbst" in d.claude.zurueck


def test_auch_uebernommen_geht_jeder_klick_durch_den_pfoertner(morph):
    d = morph()
    d.hands.target_at = lambda x, y: Target("chrome.exe", "Gmail", "Senden", "button")
    gefuehrt(d, at.antwort(at.ruf("left_click", True, coordinate=[5, 5])), antwort("Gut."))
    d.take_sentence("Ich krieg das nicht hin", True)
    assert bis(lambda: d.approval_card.open) and not d.hands.taten()
    d.take_sentence("Nein", True)
    fertig(d)
    assert karten(d) and not d.hands.taten()


def test_der_uebernommene_schritt_geht_durch_den_pfoertner(morph):
    d = morph()
    d.hands.target_at = lambda x, y: Target("chrome.exe", "Gmail", "Senden", "button")
    gefuehrt(d, antwort("Gut."))
    d.take_sentence("Morph, mach du das", False)
    assert bis(lambda: d.approval_card.open) and not d.hands.taten()
    d.take_sentence("Nein", True)
    fertig(d)
    assert karten(d) and "sekunden" not in karten(d)[0] and not d.hands.taten()


def test_ist_die_stelle_weg_klickt_er_nicht_blind(morph):
    d = gefuehrt(morph(), antwort("Gut."))
    d.tools.guide.marks.shape = lambda nummer: None
    d.take_sentence("Mach du das", True)
    fertig(d)
    assert not d.hands.taten() and "Beginnen Sie genau bei dem Schritt" in d.claude.zurueck


def test_lass_mich_das_machen_mitten_in_der_arbeit(morph):
    d = morph()
    weiter = threading.Event()
    d.claude.antworten = [at.antwort(at.ruf("oeffne", name="word")), at.antwort(at.ruf("left_click", True, coordinate=[5, 5])), at.antwort(at.ruf("fuehre", satz="Hier", x=10, y=10, x2=60, y2=40)), antwort("Gut.")]
    stream, n = d.claude.stream, []

    def warte(messages, **kw):
        n.append(1)
        if len(n) == 2:
            weiter.wait(5)
        return stream(messages=messages, **kw)
    d.claude.stream = warte
    d.take_sentence("Stell die Schrift in Word um", True)
    assert bis(lambda: len(n) == 2)
    d.take_sentence("Lass mich das machen, zeig nur", True)
    weiter.set()
    assert bis(lambda: d.tools.guide.is_waiting)
    assert not any(t[0] == "left_click" for t in d.hands.taten()) and d.claude.auftraege == ["Stell die Schrift in Word um"]
    d.take_sentence("Das reicht", True)
    fertig(d)


def test_mach_du_das_auch_wenn_das_zeigen_schon_vorbei_ist(morph):
    d = hoere_mit(morph())
    gefuehrt(d, antwort("Dort stellen Sie es ein."))
    d.take_sentence("Das reicht", True)
    fertig(d)
    sagen(d, "Nein, mach du das")
    assert "Er will, dass Sie es tun" in nachricht(d) and "eine Stelle und sagten dazu: «Hier auf Anzeige»" in nachricht(d)
    sagen(d, "Such mir Flüge")
    assert "«Hier auf Anzeige»" in nachricht(d) and "Zeigen oder tun" not in nachricht(d)  # auch in anderen Worten könnte er es meinen, das entscheidet Claude
    seit, *rest = d.tools._shown
    d.tools._shown = (seit - 700, *rest)
    sagen(d, "Schalt den Dunkelmodus ein")
    assert "Hier auf Anzeige" not in nachricht(d)


def test_ein_gewoehnliches_nein_beginnt_weiter_neu():
    assert who_acts("Nein, die andere") == "" and who_acts("Nein, ich meinte Tim") == "" and who_acts("Das mache ich selbst") == ""


# -- Aufnehmen, weniger reden, die App ----------------------------------------------------------------------------------------------------------------
def test_ich_nehme_jetzt_auf_schaltet_gleich_um_mit_derselben_stufe(morph):
    d = morph()
    sagen(d, "Ich nehme jetzt auf")
    assert d.config.values["buehne"]["videomodus"] is True and d.voice.muted and "Modus" not in d.voice.said[-1]
    sagen(d, "Aufnahme fertig")
    assert d.config.values["buehne"]["videomodus"] is False and not d.voice.muted
    sagen(d, "Morph, ich nehme jetzt auf", taste=False)
    assert d.config.values["buehne"]["videomodus"] is False and "Soll ich das tun?" in d.voice.said[-1]


def test_red_nicht_so_viel_gilt_fuer_alles_weitere_und_laesst_sich_zuruecknehmen(morph):
    d = hoere_mit(morph())
    sagen(d, "Red nicht so viel", "Such mir Flüge")
    assert d.voice.said[0] == "Gut, ich fasse mich kürzer." and "Wenig reden" in nachricht(d) and configuration.talkativeness(d.config) == "wenig" and d.habits.entries == []  # eine Einstellung, keine Gewohnheit
    sagen(d, "Red nicht so viel", "Red wieder normal", "Such mir Flüge")
    assert "Wenig reden" not in nachricht(d) and d.habits.entries == []


def test_neustart_und_protokoll_gehen_an_die_app(morph, monkeypatch, capsys):
    from morph.core import exit_codes
    from morph.app import app, app_link
    d = morph()
    d.beendet = []
    d.end = d.beendet.append
    monkeypatch.delenv("DIRIGENT_APP_PID", raising=False)
    sagen(d, "Starte dich neu")
    assert d.beendet == [] and "App in der Taskleiste" in d.voice.said[-1]  # sonst wäre er einfach aus
    monkeypatch.setenv("DIRIGENT_APP_PID", "4711")
    sagen(d, "Zeig mir dein Protokoll", "Starte dich neu")
    assert app_link.PREFIX + "protokoll" in capsys.readouterr().out and d.beendet == ["neustart"] and d.claude.auftraege == []
    sagen(d, "Morph, starte dich neu", taste=False)
    assert d.beendet == ["neustart"] and "Soll ich das tun?" in d.voice.said[-1]
    assert app.EXIT_RESTART == exit_codes.EXIT_RESTART == 14 and app.next_step(14, False, 5) == "neu" and app.next_step(14, True, 0) == "aus"
    sagen(d, "Öffne das Protokoll", "Zeig mir das Protokoll")  # ohne "dein" meint es eines am Bildschirm
    assert d.claude.auftraege == ["Öffne das Protokoll", "Zeig mir das Protokoll"]




# -- Alles zusammen: Folgen und lange Aufträge (v9-plan), Nochmal (v9-lesen) und dies hier ------------------------------------------------------------
@pytest.fixture
def explorer(weg):  # noqa: F811
    def neu():
        welt = Welt(("button", "Alles auswählen"), ("listitem", "Foto 1"), ("menuitem", "Umbenennen"))
        d = weg(welt)
        d.tools.features.no_modes, d.tools.deeds.thought = d.no_modes, lambda: d.stream.text_so_far()  # wie in Morph.__init__
        d.routines = d.tools.features.routines = LearnedRoutines(None)
        return d, welt
    return neu


UMBENENNEN = [k("Alles auswählen"), {"tu": "doppelklick", "was": "Foto 1"}, k("Umbenennen")]


def benennt_um(d, grund=""):
    r = Regie(d)
    d.take_sentence("Benenn die Fotos um", True, number=1)
    r.nimmt()
    if grund:
        r.c.antwortet(("folge", {}), text=grund)
        bis(lambda: grund.rstrip(".") in d.stream.text_so_far())
        text = r.h.service.call("folge", {"schritte": UMBENENNEN}, r.c.p.run_id)
        assert "OK" in str(text)
    else:
        assert r.tut("folge", schritte=UMBENENNEN).startswith("OK")
    return r


def test_benenn_die_fotos_um_was_machst_du_gerade_warum_und_nochmal(explorer):
    d, welt = explorer()
    r = benennt_um(d)
    d.take_sentence("Was machst du gerade?", True)
    assert "«Benenn die Fotos um»" in d.voice.said[-1] and d.is_busy() and not d.everyday.noted
    d.take_sentence("Warum hast du das gemacht?", True)  # mitten in der Arbeit, sofort, und die Arbeit läuft weiter
    assert "auf «Umbenennen» geklickt, für Ihren Auftrag «Benenn die Fotos um»" in d.voice.said[-1] and "nicht festgehalten" in d.voice.said[-1] and d.is_busy()
    r.schliesst("OK")
    zu_ende(d)
    d.take_sentence("Was hast du gemacht?", True)
    assert "auf «Alles auswählen» geklickt, doppelt auf «Foto 1» geklickt und auf «Umbenennen» geklickt" in d.voice.said[-1]
    assert [t.name for t in d.tools.deeds.last_task()[1]] == ["left_click", "double_click", "left_click"]
    n = len([p for p in d.abo.prozesse if p.geschickt.is_set()])
    d.take_sentence("Mach das nochmal", True)
    zu_ende(d)
    assert welt.clicked() == ["Alles auswählen", "Foto 1", "Umbenennen"] * 2 and len([p for p in d.abo.prozesse if p.geschickt.is_set()]) == n  # ohne Claude abgespielt
    d.take_sentence("Warum hast du das gemacht?", True)
    assert "auf «Umbenennen» geklickt" in d.voice.said[-1] and not d.is_busy()


def test_der_grund_aus_claudes_satz_vor_einer_folge(explorer):
    d, _ = explorer()
    d.voice.__class__ = type("Hoerbar", (type(d.voice),), {"shows_along": True, "say": lambda m, t, show=None: m.said.append(t)})  # nur mit Stimme sammelt der Strom mit
    r = benennt_um(d, "Ich wähle zuerst alle aus, damit der Explorer sie in einem Zug umbenennt.")
    r.schliesst("OK")
    zu_ende(d)
    d.take_sentence("Warum hast du das gemacht?", True)
    assert "Mein Grund dafür: «Ich wähle zuerst alle aus, damit der Explorer sie in einem Zug umbenennt»." in d.voice.said[-1]


def test_ein_ablauf_geht_dem_nochmal_vor(explorer):
    """"Wie letztes Mal" meint den gelernten Ablauf, wenn einer so heisst, sonst den letzten Auftrag."""
    d, _ = explorer()
    benennt_um(d).schliesst("OK")
    zu_ende(d)
    d.routines.store("Rechnung ablegen", steps=["Outlook öffnen", "Anhang speichern"])
    b = d.no_modes.interpret(understanding.understand("Mach das wie letztes Mal mit der Rechnung"), "Mach das wie letztes Mal mit der Rechnung")
    assert (b.kind, b.parts[1]) == ("ablauf", "rechnung ablegen")
    assert d.no_modes.interpret(understanding.understand("Mach das wie letztes Mal"), "Mach das wie letztes Mal").kind == "frei" and "Benenn die Fotos um" in d.once_more.meaning("Mach das wie letztes Mal")


# -- Der gewöhnliche Weg ---------------------------------------------------------------------------------------------------------------------------------
def test_ein_gewoehnlicher_auftrag_bekommt_nichts_dazu_und_wird_nicht_langsamer(morph):
    d = hoere_mit(morph())
    sagen(d, "Such mir Flüge nach Seattle")
    assert d.tools.knowledge_text() == "" and "Zeigen oder tun" not in nachricht(d) and "UNTERLAGEN" not in nachricht(d)
    t = time.perf_counter()
    for _ in range(100):
        d.no_modes.interpret(understanding.Command("frei", "Such mir Flüge nach Seattle"), "Such mir Flüge nach Seattle")
        d.no_modes.before_task("Such mir Flüge nach Seattle")
    assert (time.perf_counter() - t) / 100 < 0.01


def test_die_anweisung_an_claude_ist_kuerzer_als_vorher():
    assert len(api_brain.SYSTEM) < 11900  # vorher 11606 Zeichen; sie geht mit jedem Auftrag mit
    assert "Persistent-Modus" not in api_brain.SYSTEM and "Ordner-Modus" not in api_brain.SYSTEM


def test_neue_saetze_nennen_keinen_modus():
    for schluessel, paar in TEXTS.items():
        if schluessel.startswith(("grund.", "hier.", "unterlagen.", "merken.", "knapp.", "eigene.", "ordner.", "video.an", "video.aus", "video.stumm", "video.jetzt")) and schluessel != "video.aus_offen":
            assert not any(re.search(r"modus|\bmode\b", satz, re.I) for satz in paar) or schluessel == "hier.einstellungen", schluessel  # dort heisst es in Windows so: Dunkelmodus
    assert configuration and no_modes and T
