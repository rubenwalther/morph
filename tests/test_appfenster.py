"""Das Fenster der App ohne Browser: was die Seite schicken darf (app_window.parse_message), genau eine Antwort auf jede Änderung (Vermittler), und was ein Klick im Hauptprogramm bewirkt
(app_feed.py). Mit der echten Seite: test_app_strecke.py."""
import json
import re
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
import qt_attrappe  # noqa: E402
from morph.app import app_window as f, app_link  # noqa: E402
from morph.common import settings_catalog, configuration, texts  # noqa: E402
from morph.audio import voices  # noqa: E402
from morph.desktop import uia  # noqa: E402
from morph.app.app_feed import AppFeed, shorten  # noqa: E402
from test_alltag import bau, fertig, sagen  # noqa: E402,F401
from test_kennenlernen import STIMMEN, Mund  # noqa: E402
from page_source import read_page  # noqa: E402
from program_parts import as_python, main_code  # noqa: E402

APP = configuration.ROOT / "morph" / "web" / "app"


def zeile(**d): return "APP:" + json.dumps(d)


# -- Herein nur, was die Seite schicken darf ----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("n", [{"art": "bereit"}, {"art": "setze", "id": "mund.tempo", "wert": 1.15}, {"art": "setze", "id": "mund.nicht_hineinreden", "wert": False}, {"art": "tu", "was": "auftrag", "text": "Öffne den Kalender"},
                               {"art": "tu", "was": "nochmal", "nr": 4}, {"art": "tu", "was": "mikrofon", "auf": "aus"}, {"art": "tu", "was": "pegel", "an": True}, {"art": "schritt", "von": "name", "nach": ""},
                               {"art": "tu", "was": "einrichten", "tat": "wahl", "wert": "du", "feld": "Alex", "gang": 7}, {"art": "seite", "seite": "einstellungen", "rubrik": "darf"}])
def test_was_die_seite_schickt_kommt_an(n):
    assert f.parse_message("APP:" + json.dumps(n)) == (n, "")


@pytest.mark.parametrize("d, was", [
    ({"art": "gibtsnicht"}, "gibtsnicht"), ({"art": "tu", "was": "loesche"}, "tu loesche"), ({"art": "tu"}, "tu None"), ({"art": "setze", "id": "gehirn.max_runden", "wert": 200}, "setze (id)"),
    ({"art": "setze", "id": "mund.nicht_hineinreden", "wert": {"x": 1}}, "setze (wert)"), ({"art": "setze", "id": "mund.nicht_hineinreden"}, "setze (wert)"), ({"art": "tu", "was": "nochmal", "nr": True}, "tu nochmal (nr)"), ({"art": "tu", "was": "nochmal", "nr": "4"}, "tu nochmal (nr)"),
    ({"art": "tu", "was": "mikrofon", "auf": "laut"}, "tu mikrofon (auf)"), ({"art": "tu", "was": "anhoeren", "stimme": "x" * 500}, "tu anhoeren (stimme)"), ({"art": ["tu"]}, "?"), ({"art": "seite", "seite": "https://x.example"}, "seite (seite)")])
def test_alles_andere_wird_verworfen(d, was):
    assert f.parse_message("APP:" + json.dumps(d)) == (None, was)


@pytest.mark.parametrize("text", ["Uncaught TypeError: x", "", None, "app:{}", " APP:{\"art\":\"bereit\"}", "unbekannt APP:{\"art\":\"bereit\"}"])
def test_keine_nachricht_ist_kein_fehler(text):
    assert f.parse_message(text) == (None, "")


def test_kaputtes_und_zu_langes():
    assert f.parse_message("APP:{kaputt") == (None, "?") and f.parse_message("APP:[1]") == (None, "?")
    n, _ = f.parse_message(zeile(art="tu", was="auftrag", text="x" * 9000, geheim="y"))
    assert len(n["text"]) == 4000 and "geheim" not in n  # was die Seite dazu erfindet, kommt nicht mit


def test_die_seite_und_die_liste_kennen_dieselben_einstellungen():
    aus = read_page("app/nochaus.js").split("const EXPERIMENTS")[0]  # was noch aus ist, steht nur dort
    js = read_page("app/einstellungen.js").split("const settingText")[0] + aus
    seite = {i for i in re.findall(r"\['([\w.]+)', '(?:schalter|segment|wahl|text|rufname|schieber|zahl|taste|mikrofon|woerter|stimme|aussehen|modell|stufen|schirm)'", js)} | {"kosten.je_auftrag", "kosten.je_tag", "kosten.je_monat"}
    dort = re.findall(r"\{ id: '([\w.]+)'", aus)
    assert len(dort) == len(set(dort)) and not (set(dort) - {settings_catalog.LISTENING}) & seite  # nichts steht doppelt
    seite |= set(dort)
    assert seite == set(f.SHOWN_SETTINGS)
    for i in f.SHOWN_SETTINGS:
        if i not in (f.AUTOSTART,):
            hier, _ = f.to_core(i, "x", "de")
            assert hier in settings_catalog.SETTINGS_BY_ID or hier == settings_catalog.LISTENING, i


def test_jedes_wort_der_seite_ist_ihr_erlaubt():
    """Was in den Skripten der Seite steht, kennt auch die Liste: Sonst täte ein neuer Knopf nichts."""
    skripte = "\n".join(read_page(f"app/{p.name}") for p in APP.glob("*.js") if not p.name.startswith(("beispiel", "bedienung", "eintippen")))
    for was in set(re.findall(r"art: 'tu', was: '(\w+)'", skripte)):
        assert was in f.ACTIONS, was
    for art in set(re.findall(r"send\(\{ art: '(\w+)'", skripte)):
        assert art in f.ALLOWED or art == "tu", art


# -- Der Vermittler ---------------------------------------------------------------------------------------------------------------------------------------------------
class Kern:
    """Ein Hauptprogramm, das sich merkt, was kam."""
    def __init__(self): self.kam, self.an = [], True
    def __call__(self, art, daten):
        if self.an:
            self.kam.append((art, daten))
        return self.an


@pytest.fixture
def v(monkeypatch, tmp_path):
    for n in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / n).write_text((configuration.ROOT / n).read_text(encoding="utf-8"), encoding="utf-8")
    configuration.save_value(tmp_path / "einstellungen.toml", "ohr", "sprache", "de")  # öffentlich beginnt er auf Englisch
    monkeypatch.setattr(configuration, "ROOT", tmp_path)
    kern, hier, seite, uhr = Kern(), [], [], []
    v = f.Mediator(kern, lambda was, n: hier.append((was, n)), configuration.read_leniently, lambda ms, tut: uhr.append(tut), lambda: "Morph")
    v.js, v.k, v.h, v.s, v.uhren = seite.append, kern, hier, seite, uhr
    v.from_page(zeile(art="bereit"))
    v.from_core("stand", {"werte": settings_catalog.current_values(configuration.read_leniently()) | {"stimme": "windows:Katja"}})
    seite.clear(), kern.kam.clear()
    return v


def antworten(v, id_): return [n for n in v.s if n["art"] == "abgelehnt" and n["id"] == id_ or n["art"] == "einstellungen" and id_ in n.get("werte", {})]


def test_die_seite_bekommt_beim_laden_alles(v):
    v.s.clear()
    v.add_line("Bereit.", "normal")
    v.from_core("lage", {"zustand": "ruht", "mikrofon": "name", "fremd": "x"})
    v.from_page(zeile(art="bereit"))
    arten = [n["art"] for n in v.s]
    assert {"fenster", "einstellungen", "zuletzt", "kosten", "protokoll", "lage"} <= set(arten) and v.k.kam[-1] == ("stand", {})
    ganz = next(n for n in v.s if n.get("ganz"))
    assert ganz["werte"]["name"] == "Morph" and ganz["werte"]["mund.tempo"] == 1.0 and ganz["werte"]["mund.stimme"] == "windows:Katja" and set(ganz["werte"]) == set(f.SHOWN_SETTINGS) - {f.AUTOSTART}
    assert next(n for n in v.s if n["art"] == "protokoll")["zeilen"][-1]["text"] == "Bereit." and [n for n in v.s if n["art"] == "lage"][-1] == {"art": "lage", "zustand": "ruht", "mikrofon": "name"}


@pytest.mark.parametrize("id_, wert, hier, dort", [("name", "Kiwi", "ohr.name", "Kiwi"), ("anrede", "du", "nutzer.anrede", "du"), ("mund.stimme", "windows:Stefan", "mund.stimme_de", "windows:Stefan"), ("gehirn.konto", "second", "gehirn.konto", configuration.SECOND_ACCOUNT),
                                                  ("ohr.hoert", "immer", "ohr.hoert", "immer"), ("buehne.figur", 1.25, "buehne.figur", 1.25)])
def test_jede_aenderung_bekommt_genau_eine_antwort(v, id_, wert, hier, dort):
    v.from_page(zeile(art="setze", id=id_, wert=wert))
    assert v.k.kam == [("setze", {"id": hier, "wert": dort})] and antworten(v, id_) == []
    v.from_core("stand", {"werte": {"stimme" if id_ == "mund.stimme" else hier: dort}})  # kommt der Stand zuerst, ist er noch nicht die Antwort
    assert antworten(v, id_) == []
    v.from_core("gesetzt", {"id": hier, "gilt": "sofort", "wert": dort})
    v.from_core("stand", {"werte": {"stimme" if id_ == "mund.stimme" else hier: dort}})
    assert [n["werte"][id_] for n in antworten(v, id_)] == [wert]


def test_ein_nein_kommt_mit_seinem_grund(v):
    v.from_page(zeile(art="setze", id="gehirn.weg", wert="abo"))
    v.from_core("gesetzt", {"id": "gehirn.weg", "fehler": "Claude Code fehlt."})
    assert antworten(v, "gehirn.weg") == [{"art": "abgelehnt", "id": "gehirn.weg", "grund": "Claude Code fehlt."}]


def test_geht_er_mittendrin_aus_bleibt_keine_antwort_offen(v):
    for w in (True, False, True):
        v.from_page(zeile(art="setze", id="mund.nicht_hineinreden", wert=w))
    v.from_page(zeile(art="setze", id="name", wert="Kiwi"))
    v.k.an = False
    v.core_stopped("Mikrofon gesperrt")
    assert len([n for n in v.s if n["art"] == "abgelehnt"]) == 4 and not +v.open
    assert v.s[-1] == {"art": "lage", "zustand": "aus", "grund": "Mikrofon gesperrt"} and {"art": "zuletzt", "eintraege": []} in v.s


def test_scheitert_er_an_einer_datei_oeffnet_die_app_genau_diese(v):
    v.k.an = False
    v.core_stopped("einstellungen.toml, Zeile 158: ...", file="einstellungen.toml")
    assert v.s[-1] == {"art": "lage", "zustand": "aus", "grund": "einstellungen.toml, Zeile 158: ...", "datei": "einstellungen.toml"}
    v.h.clear()
    v.from_page(zeile(art="tu", was="datei"))
    assert v.h == [("datei", {"art": "tu", "was": "datei"})] and not v.k.kam  # welche, fragt die App die Einstellungen selbst (configuration.broken_file), nie die Seite
    v.from_page(zeile(art="tu", was="datei", datei="C:/anderes.toml"))
    assert not any("anderes" in str(x) for x in v.h)
    v.core_started()
    assert v.s[-1] == {"art": "lage", "zustand": "laedt"}


def test_ohne_ihn_geht_es_in_die_datei(v):
    v.k.an = False
    v.core_stopped()
    v.s.clear()
    v.from_page(zeile(art="setze", id="buehne.schrift", wert=1.3))
    assert antworten(v, "buehne.schrift")[0]["werte"] == {"buehne.schrift": 1.3} and configuration.size_of(configuration.read_leniently(), "schrift") == 1.3
    v.from_page(zeile(art="setze", id="ohr.hoert", wert="taste"))
    assert settings_catalog.listening_mode(configuration.read_leniently()) == "taste" and len(antworten(v, "ohr.hoert")) == 1
    v.from_page(zeile(art="setze", id="mund.tempo", wert=9))
    assert "Von 0.65 bis 1.6" in antworten(v, "mund.tempo")[0]["grund"]
    v.from_page(zeile(art="tu", was="auftrag", text="Öffne Word"))
    assert v.s[-1] == {"art": "meldung", "text": texts.T("kon.app.nein.aus"), "rot": True}


def test_derselbe_name_nochmals_heisst_trotzdem(v):
    v.from_page(zeile(art="setze", id="name", wert="Max"))
    v.from_core("gesetzt", {"id": "ohr.name", "fehler": "Max ist kurz.", "nochmals": True})
    v.from_page(zeile(art="setze", id="name", wert="Mia"))
    assert "trotzdem" not in v.k.kam[-1][1]
    v.from_core("gesetzt", {"id": "ohr.name", "fehler": "Mia ist kurz.", "nochmals": True})
    v.from_page(zeile(art="setze", id="name", wert="Mia"))
    assert v.k.kam[-1] == ("setze", {"id": "ohr.name", "wert": "Mia", "trotzdem": True})


def test_verworfenes_steht_im_protokoll_und_zaehlt_als_antwort(v):
    v.from_page(zeile(art="setze", id="gehirn.max_runden", wert=200))
    v.from_page(zeile(art="tu", was="loesche"))
    assert v.k.kam == [] and [n["id"] for n in v.s if n["art"] == "abgelehnt"] == ["gehirn.max_runden"]
    assert [z["klasse"] for z in v.lines] == ["fehler", "fehler"] and "tu loesche" in v.lines[-1]["text"]
    for _ in range(100):
        v.from_page("APP:{kaputt")
    assert len(v.lines) == 20  # es läuft nicht voll


def test_eingespielt_gilt_nicht_solange_er_arbeitet(v):
    v.from_core("lage", {"zustand": "denkt", "mikrofon": "name"})
    v.from_page(zeile(art="setze", id="freigabe.ja_ohne_taste", wert=True), is_foreign=True)
    v.from_page(zeile(art="tu", was="auftrag", text="Schick es ab"), is_foreign=True)
    assert v.k.kam == [] and len(antworten(v, "freigabe.ja_ohne_taste")) == 1 and v.s[-1]["art"] == "meldung"
    v.from_page(zeile(art="tu", was="anhalten"), is_foreign=True)
    v.from_page(zeile(art="tu", was="auftrag", text="Halt, nimm Word"))
    assert [d.get("was") for _, d in v.k.kam] == ["anhalten", "auftrag"]
    v.from_core("lage", {"zustand": "ruht", "mikrofon": "name"})
    v.from_page(zeile(art="setze", id="mund.nicht_hineinreden", wert=False), is_foreign=True)  # ein Fernzugriff von aussen darf, solange er nichts tut
    assert v.k.kam[-1][0] == "setze"


def test_zeilen_kommen_gebuendelt(v):
    for i in range(80):
        v.add_line(f"Zeile {i}")
    assert v.s == [] and len(v.uhren) == 1
    v.uhren.pop()()
    assert len(v.s) == 1 and len(v.s[0]["zeilen"]) == 80 and v.s[0]["neu"] is True
    v.add_line("  ! rot", "fehler")
    assert v.log_text(only_errors=True).endswith("! rot") and len(v.log_text().splitlines()) == 81 and len(v.log_text(limit=10).splitlines()) == 10


def test_der_erste_start_oeffnet_das_fenster_einmal(v):
    n = {"art": "einrichten", "schritt": "hallo", "stand": "wartet"}
    assert v.from_core("einrichten", {"laeuft": True, "nachrichten": [n, {"art": "abgelehnt", "id": "x"}, 3]}) is True and v.s == [n]
    assert v.from_core("einrichten", {"laeuft": True, "nachrichten": [n]}) is False
    v.s.clear()
    v.from_page(zeile(art="bereit"))
    assert v.s[-1] == n  # nach einem Neuladen geht es dort weiter
    v.from_page(zeile(art="seite", seite="einrichten"))
    v.from_core("einrichten", {"laeuft": False, "nachrichten": []})
    assert v.s[-1] == {"art": "ansicht", "seite": "start", "rubrik": ""}


@pytest.mark.parametrize("seite, schrift, platz, soll", [("start", 1, (1920, 1040), (520, 580)), ("einstellungen", 1.3, (1920, 1040), (1222, 910)), ("einstellungen", 1.3, (1280, 720), (1222, 660)), ("gibtsnicht", 1, (800, 600), (520, 540))])
def test_wie_gross_das_fenster_ist(seite, schrift, platz, soll):
    assert f.window_size(seite, schrift, platz) == soll


# -- Das Fenster selbst: nichts aus dem Netz, keine fremde Adresse --------------------------------------------------------------------------------------------------------
def test_es_laedt_nur_die_eigene_seite(v, monkeypatch):
    qt_attrappe.lade(monkeypatch)
    from PySide6.QtCore import QUrl
    w = f.build_window(v, lambda: "Kiwi", on_failure=lambda g: None)
    blatt, waechter = w.page, w.profile.waechter
    for ziel, darf in ((str(f.PAGE_FILE), True), ("/etc/passwd", False), (str(f.PAGE_FILE) + "x", False)):
        assert blatt.acceptNavigationRequest(QUrl.fromLocalFile(ziel), 0, True) is darf
    assert not blatt.acceptNavigationRequest(QUrl("https://example.com/"), 0, True) and blatt.createWindow(1) is None

    def zu(url):
        why_blocked = []
        waechter.interceptRequest(N(requestUrl=lambda: QUrl(url), block=why_blocked.append))
        return why_blocked == [True]
    web = f.PAGE_FILE.parent.parent
    assert not zu(f"file://{web}/app/app.js") and not zu(f"file://{web}/buehne.css") and not zu("data:image/png;base64,x")
    assert zu("https://example.com/x.js") and zu("file:///etc/passwd") and zu("http://127.0.0.1:1/") and zu(f"file://{web}/../einstellungen.privat.toml") and zu("ws://x/")
    assert blatt.rules == {1: False, 2: False, 3: False}


def test_es_merkt_sich_wie_gross_man_es_zieht(v, monkeypatch):
    qt_attrappe.lade(monkeypatch)
    w = f.build_window(v, lambda: "Kiwi")
    assert w.masse_ == (520, 580)
    w.fit_to_page("einstellungen")
    assert w.masse_ == (940, 700)
    w.resize(1100, 800)  # er zieht sie grösser
    w.fit_to_page("start")
    w.fit_to_page("einstellungen")
    assert w.masse_ == (1100, 800)
    w.place = (1500, 900)
    w.show()
    w.fit_to_page("start")
    w.fit_to_page("einstellungen")
    assert w.x() + 1100 <= 1920 and w.y() + 800 <= 1040


def test_kleiner_als_sein_inhalt_laesst_es_sich_nicht_ziehen(v, monkeypatch):
    """Wie wenig genügt, misst test_app_seiten.py. Auf einem kleinen Bildschirm nie grösser als der."""
    qt_attrappe.lade(monkeypatch)
    w = f.build_window(v, lambda: "Kiwi")
    w.resize(200, 100)
    assert w.masse_ == w.mindestens == (380, 400)
    v.values["buehne.schrift"] = 1.3
    w.fit_to_page("start")
    assert w.mindestens == (494, 520) and f.window_size("mindestens", 1.3, (1092, 574)) == (494, 514)


# -- Im Hauptprogramm ---------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def d(bau, monkeypatch):  # noqa: F811
    d = bau()
    d.voice = Mund()
    d.voice.identifier = lambda: STIMMEN[0].identifier
    d.approval_card.voice, d.warm_up = d.voice, lambda: None
    d.kam = []
    a = d._for_app = AppFeed(d, lambda art, daten: d.kam.append((art, json.loads(json.dumps(daten)))))
    a.is_connected = True
    monkeypatch.setattr(voices, "available", lambda mund, sp: list(STIMMEN))
    monkeypatch.setattr(voices, "has_piper", lambda: True)
    d.letzte = lambda art: next((n for a, n in reversed(d.kam) if a == art), None)
    d.click = lambda art="tu", **n: app_link.take(d, app_link.format_message(art, n))
    d.ear.deaf = lambda: False
    return d


def warte(bis, s=5.0):
    ende = time.monotonic() + s
    while time.monotonic() < ende and not bis():
        time.sleep(0.01)
    return bis()


def jetzt(d):
    d.figure.check()  # sonst die Tastenschleife
    return d.for_app.status()


def test_die_letzten_auftraege_stehen_nur_im_speicher(d, tmp_path):
    d.click(was="auftrag", text="Morph, vergleiche die Preise der drei Läden")
    fertig(d)
    e, = d.letzte("zuletzt")["eintraege"]
    assert e | {"text": "Vergleiche die Preise der drei Läden", "wie": "fertig", "tag": "heute", "nochmal": True} == e and re.fullmatch(r"\d\d:\d\d", e["wann"])
    assert not any("Läden" in str(z) for z in d.log.lines) and not any("Läden" in p.read_text(encoding="utf-8", errors="replace") for p in tmp_path.rglob("*") if p.is_file())
    d.click(was="nochmal", nr=e["nr"])
    fertig(d)
    assert len(d.letzte("zuletzt")["eintraege"]) == 2 and d.claude.auftraege[1] == "vergleiche die Preise der drei Läden"
    d.click(was="nochmal", nr=99)
    assert len(d.claude.auftraege) == 2


def test_was_nicht_ging_und_was_angehalten_wurde(d):
    d.claude.antworten = [RuntimeError("x")]
    d.take_sentence("Lies meine Mails", True)
    fertig(d)
    assert d.letzte("zuletzt")["eintraege"][0]["wie"] == "fehler" and jetzt(d)["zustand"] == "fehler" and jetzt(d)["grund"]
    d.claude.warte = threading.Event()
    d.take_sentence("Such mir Flüge", True)
    assert warte(lambda: jetzt(d)["zustand"] == "denkt" and jetzt(d)["tut"] == "Such mir Flüge")
    d.click(was="anhalten")
    assert warte(d.stop.is_set)
    d.claude.warte.set()
    fertig(d)
    e = d.letzte("zuletzt")["eintraege"][0]
    assert e["wie"] == "angehalten" and e["mehr"] == "" and jetzt(d)["zustand"] == "gestoppt"


def test_ein_alter_auftrag_meint_nie_den_neuen(d):
    a = d.for_app
    alt = a.task_started("Der alte")

    def ende():
        threading.current_thread().eintrag = alt
        neu.append(a.task_started("Der neue"))
        a.task_result("fehler", "Kein Netz.")
        a.task_ended(alt)
    neu = []
    t = threading.Thread(target=ende)
    t.start()
    t.join()
    assert (alt["wie"], neu[0]["wie"]) == ("fehler", "fertig") and a._current is neu[0]


def test_eine_kaputte_anzeige_haelt_die_tasten_nicht_auf(d, monkeypatch):
    monkeypatch.setattr(d.for_app, "status", lambda: 1 / 0)
    for _ in range(5):
        d.for_app.check()
    assert len([z for z in d.log.lines if z["ereignis"] == "fehler_app"]) == 1


def test_was_ein_chat_wollte_laesst_sich_nicht_mit_einem_klick_wiederholen(d):
    d.chat.task_from_chat = True
    d.run_task("Öffne die Bank")
    d.work.join(5)
    assert d.letzte("zuletzt")["eintraege"][0]["nochmal"] is False


def test_ein_ruf_zur_probe_ist_kein_auftrag(d):
    d.click(was="rufprobe", an=True)
    d.take_sentence("Es regnet schon wieder", False)
    assert d.letzte("gerufen") is None
    d.take_sentence("Morph, öffne Spotify", False)
    assert d.letzte("gerufen") == {"gehoert": True} and d.apps.auf == [] and not d.claude.auftraege
    d.take_sentence("Morph, öffne Spotify", False)
    fertig(d)
    assert d.apps.auf == ["spotify"]


def test_die_probe_laesst_das_mikrofon_wie_es_war(d, monkeypatch):
    from morph.app import app_feed
    monkeypatch.setattr(app_feed, "CALL_TEST_S", 0.05)
    d.ear.listening.clear()
    d.click(was="rufprobe", an=True)
    assert d.ear.listening.is_set()
    assert warte(lambda: d.letzte("gerufen") == {"gehoert": False}) and not d.ear.listening.is_set()
    d.click(was="rufprobe", an=True)
    d.click(was="rufprobe", an=False)
    assert not d.ear.listening.is_set()


def test_das_mikrofon_aus_und_wieder_an(d):
    d.click(was="mikrofon", auf="aus")
    assert d.for_app.microphone() == "aus" and not d.ear.listening.is_set()
    d.take_sentence("Danke", True)
    fertig(d)
    assert not d.ear.listening.is_set()  # ein getippter Satz weckt ihn nicht
    d.click(was="mikrofon", auf="immer")
    assert d.for_app.microphone() == "immer" and d.ear.listening.is_set() and d.always_listens()
    d.click(was="mikrofon", auf="name")
    assert d.for_app.microphone() == "name" and not d.always_listens()
    d.ear.deaf = lambda: True
    assert d.for_app.microphone() == "fehlt"


def test_der_balken_kommt_nur_solange_man_ihn_sieht(d):
    d.click(was="pegel", an=True)
    d.ear.on_volume(0.05)
    d.ear.on_volume(0.05)  # gleich danach: zu schnell für den Balken
    assert [n for a, n in d.kam if a == "pegel"] == [{"wert": 0.6}]
    d.click(was="pegel", an=False)
    assert d.ear.on_volume is None


def test_die_neue_taste_gilt_erst_nach_dem_loslassen(d):
    unten = {"f9"}
    d.windows.is_pressed, d.talk_key.name = lambda t: t in unten, "rshift"
    d.click(was="taste_waehlen", an=True)
    time.sleep(0.1)
    unten.add("f8")  # f9 klemmt schon vorher
    time.sleep(0.1)
    assert d.config["tasten"]["sprechen"] == "rshift"
    unten.discard("f8")
    assert warte(lambda: d.letzte("taste") == {"id": "f8"}) and d.config["tasten"]["sprechen"] == "f8"
    d.click(was="taste_waehlen", an=True)
    d.click(was="taste_waehlen", an=False)
    time.sleep(0.1)
    assert len([1 for a, _ in d.kam if a == "taste"]) == 1


def test_eine_stimme_hoeren_und_laden(d, monkeypatch, tmp_path):
    from morph.audio import voice
    d.click(was="anhoeren", stimme="windows:Katja")
    assert warte(lambda: [n["stimme"] for a, n in d.kam if a == "stimme_spielt"] == ["windows:Katja", ""]) and d.voice.said == [texts.T("kon.app.hoerprobe")]
    d.voice.piper_model, geholt = tmp_path / "piper" / "x.onnx", []
    monkeypatch.setattr(voice, "download_piper", lambda name, ordner, melde: geholt.append(name))
    d.click(was="stimme_laden", stimme="piper:de_DE-kerstin-low")
    assert warte(lambda: d.letzte("stand") is not None and "wahl" in d.letzte("stand")) and geholt == ["de_DE-kerstin-low"] and "Kerstin" in d.letzte("meldung")["text"]
    monkeypatch.setattr(voice, "download_piper", lambda *a: (_ for _ in ()).throw(OSError(28, "voll")))
    d.click(was="stimme_laden", stimme="piper:de_DE-kerstin-low")
    assert warte(lambda: d.letzte("meldung").get("rot")) and warte(lambda: not voices.choice_of(d)._downloading)
    d.click(was="stimme_laden", stimme="piper:../../x")  # nur, was im Katalog steht
    assert d.letzte("meldung")["rot"] and len(geholt) == 1


def test_auch_ein_programmfehler_ist_eine_antwort(d, monkeypatch):
    monkeypatch.setattr(settings_catalog, "change", lambda *a: 1 / 0)
    d.click("setze", id="mund.nicht_hineinreden", wert=False)
    assert "ZeroDivisionError" in d.letzte("gesetzt")["fehler"]


def test_die_auswahl_faellt_nie_ganz_aus(d, monkeypatch):
    """Antwortet Windows auf eine Frage nicht, fehlt nur diese Liste."""
    from morph.brain import subscription_brain
    from morph.audio import audio_inputs
    monkeypatch.setattr(audio_inputs, "connected_inputs", lambda: 1 / 0)
    monkeypatch.setattr(subscription_brain, "find_claude", lambda: ["claude"])
    d.api_is_ready, d.eyes = lambda: True, at.Augen()
    d.for_app.send_everything()
    wahl = [n for a, n in d.kam if a == "stand"][-1]
    assert wahl["wahl"]["ohr.mikrofon"] == [] and [m["name"] for m in wahl["wahl"]["gehirn.modell"]] == ["Haiku 5.5", "Sonnet 5.5", "Opus 5.5", "Opus 5.6", "Fable 5.2"] and wahl["schirme"] == []
    assert [s["wert"] for s in wahl["wahl"]["stimme"]][:2] == [s.identifier for s in STIMMEN] and {w["wert"]: w["fehlt"] for w in wahl["wahl"]["gehirn.weg"]}["abo"] is False


@pytest.mark.parametrize("gewaehlt, soll", [("maus", ["links", "mitte", "rechts"]), ("links", ["links", "mitte", "rechts"]), ("haupt", ["links", "haupt", "rechts"])])
def test_so_heissen_die_bildschirme(d, gewaehlt, soll):
    d.config.values["augen"]["bildschirm"] = gewaehlt
    d.eyes = N(all_screens=lambda: [(-1920, 0, 1920, 1080), (0, 0, 2560, 1440), (2560, 0, 1080, 1920)], fixed_screen=lambda: {"links": 0, "haupt": 1}.get(gewaehlt))
    assert [s["wert"] for s in d.for_app.screens()] == soll


def test_links_ist_der_hauptbildschirm(d):
    d.config.values["augen"]["bildschirm"] = "links"
    d.eyes = N(all_screens=lambda: [(0, 0, 2560, 1440), (2560, 0, 1920, 1080)], fixed_screen=lambda: 0)
    assert [s["wert"] for s in d.for_app.screens()] == ["links", "rechts"]  # der gewählte heisst, wie er gewählt wurde: Sonst wäre keiner angekreuzt


def test_uebereinander_heissen_sie_oben_und_unten(d):
    """Test mit dem Kollegen, 23.12.: Er nannte den oberen Bildschirm den rechten."""
    d.eyes = N(all_screens=lambda: [(0, 0, 2560, 1440), (0, -1080, 1920, 1080)], fixed_screen=lambda: None)
    assert [(s["wert"], s.get("name")) for s in d.for_app.screens()] == [("unten", None), ("oben", None)]
    assert settings_catalog.validated(settings_catalog.SETTINGS_BY_ID["augen.bildschirm"], "links oben") == "links oben"  # vier im Viereck


def test_mit_der_stimme_umgestellt_erfaehrt_es_die_app(d):
    d.for_app.check()
    assert d.letzte("stand") is None  # solange kein Fenster fragte, wird nichts verglichen
    d.for_app._was_asked = True
    d.for_app.check()
    sagen(d, "Mach die Tafel hell")
    d.for_app._next_settings_check = 0
    d.for_app.check()
    assert d.letzte("stand") == {"werte": {"buehne.aussehen": "hell"}}


def test_beim_laden_kann_man_schon_schreiben(d):
    d.figure.loading, d.ear = True, None
    assert d.for_app.status() == {"zustand": "laedt", "mikrofon": "name"}
    d.figure.loading = False
    assert d.for_app.status()["mikrofon"] == "fehlt"
    haupt = main_code()
    los = haupt[haupt.index("    def run(self) -> None:"):]
    assert los.index("target=self.read_console") < los.index("load_recogniser(self.config")  # sonst bliebe jeder Klick liegen, beim ersten Mal minutenlang


def test_kurz():
    assert shorten("a b  c", 10) == "a b c" and shorten("eins zwei drei", 9) == "eins …" and shorten(None, 5) == ""


def test_die_probe_antwortet_oder_nicht(d):
    threading.Timer(0.05, lambda: d.click("probe", ok=True, ms=900)).start()
    assert d.for_app.probe(3)["ms"] == 900 and d.kam[-1] == ("probe", {}) and d.for_app.probe(0.05) == {}


@pytest.mark.parametrize("antwort, geht", [({"ok": True, "ms": 900}, True), ({"ok": True, "ms": 20, "schon_da": True, "liegt": True, "vorn": True}, True), ({"ok": False, "grund": "ImportError"}, "ImportError"), ({}, "antwortet nicht"),
                                           ({"ok": True, "ms": 9, "liegt": False, "vorn": True}, "auf keinem Bildschirm"), ({"ok": True, "ms": 9, "liegt": True, "vorn": False}, "nicht nach vorn")])
def test_pruef_dich_schaut_nach_dem_fenster(monkeypatch, antwort, geht):
    from morph.self_checks import self_test as st
    tut = next(p for p in st.CHECKS if p.name == "app").does

    def soll(stimmt, grund):
        if not stimmt:
            raise st.Fails(grund)
    u = N(expect=soll, morph=N(for_app=N(probe=lambda s: antwort)))
    monkeypatch.delenv(app_link.TOKEN_VARIABLE, raising=False)
    with pytest.raises(st.Skipped):
        tut(u)
    monkeypatch.setenv(app_link.TOKEN_VARIABLE, "1")
    if geht is True:
        assert "Seite antwortet" in tut(u)
    else:
        with pytest.raises(st.Fails, match=geht):
            tut(u)


# -- Das Fenster der App auf seinen Bildern und unter seiner Hand ----------------------------------------------------------------------------------------------------------
def test_das_fenster_ist_auf_seinen_bildern_schwarz_wie_es_auch_heisst():
    from morph.safety.gatekeeper import why_blocked
    assert as_python("replace(window, title=configuration.OWN_TITLES[1]) if uia.pid_of(window.hwnd) in uia.APP_PIDS else window") in main_code()
    assert why_blocked("pythonw.exe", configuration.OWN_TITLES[1], configuration.read().rules) and why_blocked("pythonw.exe", texts.T("kon.app.titel"), configuration.read().rules)


def test_dort_klickt_er_nie(monkeypatch):
    monkeypatch.setattr(uia.w, "user32", N(WindowFromPoint=lambda p: 5, GetForegroundWindow=lambda: 5), raising=False)
    monkeypatch.setattr(uia.w, "root", lambda h: h, raising=False)
    monkeypatch.setattr(uia, "pid_of", lambda h: 4242)
    monkeypatch.setattr(uia, "APP_PIDS", {4242})
    assert uia.target_at(10, 10) is uia.APP and uia.target_in_focus() is uia.APP


def test_was_man_im_fenster_tippt_gilt_dem_programm_dahinter(bau, monkeypatch):  # noqa: F811
    d = bau()
    del d._own_window_away
    vorn = []
    d.windows.user32, d.windows.title_of, d.windows.bring_to_front = N(GetForegroundWindow=lambda: 77), lambda h: "Kiwi", vorn.append
    monkeypatch.setattr(uia, "pid_of", lambda h: 4242 if h == 77 else 1)
    monkeypatch.setattr(uia, "APP_PIDS", {4242})
    d._own_window_away()
    assert vorn == [3]  # der Editor, in dem er vorher war
    monkeypatch.setattr(uia, "APP_PIDS", set())
    d._own_window_away()
    assert vorn == [3]
