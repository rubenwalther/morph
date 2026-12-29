"""Die drei Schritte beim allerersten Start (first_try.py): Mikrofon, Taste und Satz, seine Stimme. Mit der Maus allein, ohne dass er von selbst redet, und kein Satz wird dabei ein Auftrag.
Der ganze Weg eines Satzes (satz) mit Attrappen nur für Windows; die Zeit stellt der Test."""
import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.app import first_try, app_link  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.audio import hearing  # noqa: E402
from morph.app.app_feed import AppFeed  # noqa: E402
from test_alltag import bau  # noqa: E402,F401
from test_kennenlernen import los, warte_bis  # noqa: E402,F401

pytestmark = [pytest.mark.erstprobe, pytest.mark.kennenlernen]
MB = 1_000_000


@pytest.fixture
def neu(los, tmp_path, monkeypatch):  # noqa: F811
    """Ein Hauptprogramm, frisch gestartet, mit offenem Fenster. d.wait(s): so viele Sekunden vergehen. d.sagt(satz, s): mit gehaltener Taste, nach s Sekunden erkannt."""
    monkeypatch.setattr(app_link, "is_app_connected", lambda: True)
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "hub"))

    def mach(fenster=True, hoert=True, datei=None):
        d = los(starten=False, daten=tmp_path / "kennenlernen.json")
        d.bilder, versatz = [], [0.0]
        p = d._first_try = first_try.FirstTry(d, datei or tmp_path / "erstprobe.json", d.bilder.append, lambda: time.monotonic() + versatz[0], uses_thread=False)
        d.figure.loading, d.ear.on_cpu = not hoert, True
        d._for_app = AppFeed(d, lambda *a: None)

        def warte(s=2.0, schritt=0.5):
            for _ in range(round(s / schritt)):
                versatz[0] += schritt
                p.tick()

        def sagt(satz, s=1.2, taste=True):
            d.take_sentence(satz, taste, s, sentence_end=time.monotonic() - s, number=7)
            p.tick()
        d.warte, d.sagt, d.click = warte, sagt, lambda tat, wert="": d.for_app.take("tu", {"was": "erstprobe", "tat": tat, "wert": wert})
        assert p.at_startup()
        if fenster:
            d.click("da")
        if hoert:
            p.ready()
            p.tick()
        return d
    return mach


def bild(d): return d.first_try.page_state()


def reden(d, laut=0.05):
    """Eine halbe Sekunde Stimme am Mikrofon, wie sie vom Ohr kommt."""
    for i in range(30):
        d.for_app.on_volume(laut if i % 3 else 0.002)


def test_der_ganze_weg_mit_der_maus_und_er_redet_nie_von_selbst(neu):
    d = neu()
    assert bild(d)["schritt"] == "mikrofon" and bild(d)["laedt"] is None and d.voice.said == []
    reden(d)
    assert bild(d)["stand"] == {"mikrofon": "gut"} and bild(d)["schritt"] == "mikrofon"  # weiter geht es erst auf den Klick
    d.click("weiter")
    d.key[0] = True
    d.warte(1)
    assert bild(d)["taste"] and bild(d)["haltung"] == "hoert"
    d.key[0] = False
    d.sagt("Öffne Spotify", 1.24)
    assert (b := bild(d))["gehoert"] == "Öffne Spotify" and b["dauer"] == 1.2 and b["stand"]["sprechen"] == "gut" and b["kleiner"] is None
    assert not d.apps.auf and not d.claude.auftraege and d.voice.said == []  # er zeigt es nur
    d.click("weiter")
    d.click("hoeren")
    warte_bis(lambda: bild(d)["gespielt"])
    assert len(d.voice.said) == 1 and "So klinge ich" in d.voice.said[0]
    d.click("ja")
    assert bild(d)["schritt"] == "fertig" and set(bild(d)["stand"].values()) == {"gut"}
    d.click("weiter")
    assert d.bilder[-1] == {} and not d.introduction.is_running and len(d.voice.said) == 1  # das Gespräch stand nur zur Wahl
    d.introduction.offer_when_ready()
    assert d.everyday.offer is None and "fertig" in json.loads(d.first_try.file.read_text())
    d.sagt("Öffne Spotify")
    assert d.apps.auf == ["spotify"]  # ab jetzt ist es ein Auftrag
    assert not [z for z in d.log.lines if z["ereignis"].startswith("fehler")]


def test_solange_das_sprachmodell_laedt_steht_da_wie_weit_es_ist(neu, tmp_path):
    d = neu(hoert=False)
    ordner = tmp_path / "hub" / "models--Systran--faster-whisper-small" / "blobs"
    d.first_try.loading_started("small", not hearing.model_is_here("small"))
    ordner.mkdir(parents=True)
    (ordner / "alt.incomplete").write_bytes(b"x" * 1000)  # von einem Abbruch
    with (ordner / "neu.incomplete").open("wb") as f:
        f.truncate(210 * MB)
    d.warte(0.5)
    assert (b := bild(d))["laedt"] == {"modell": "small", "neu": True, "mb": 210, "von": 486, "fehler": ""} and not b["hoert"] and b["haltung"] == "laedt"
    reden(d)
    d.warte(30)
    assert bild(d)["stand"] == {} and bild(d)["grund"] == ""  # er hört noch nicht, also klemmt auch nichts
    d.click("geh", "stimme")  # seine Stimme geht schon
    d.click("hoeren")
    warte_bis(lambda: bild(d)["gespielt"])
    d.click("ja")
    d.first_try.ready()
    d.click("geh", "mikrofon")
    assert bild(d)["hoert"] and bild(d)["laedt"] is None


def test_ohne_internet_steht_da_ein_knopf_statt_dass_er_ausgeht(neu):
    d, antwort = neu(hoert=False), []
    t = threading.Thread(target=lambda: antwort.append(d.first_try.wants_retry()))
    t.start()
    warte_bis(lambda: bild(d)["laedt"]["fehler"] == "netz")
    d.click("nochmals")
    t.join(5)
    assert antwort == [True] and bild(d)["laedt"]["fehler"] == ""
    d.click("fort")
    assert d.first_try.wants_retry() is False  # niemand sieht es: Dann sagt er es wie bisher und geht aus


def test_jeder_schritt_laesst_sich_ueberspringen_und_wiederholen(neu):
    d = neu()
    for _ in range(3):
        d.click("weiter")
    assert bild(d)["schritt"] == "fertig" and set(bild(d)["stand"].values()) == {"uebersprungen"}
    d.click("geh", "sprechen")
    d.sagt("Guten Morgen")
    d.click("nochmals")
    assert (b := bild(d))["schritt"] == "sprechen" and b["gehoert"] == "" and b["stand"]["sprechen"] == "gut"
    d.click("spaeter")
    assert bild(d)["schritt"] == "fertig" and "fertig" in json.loads(d.first_try.file.read_text())  # dort steht, wo er sie wiederfindet; von selbst kommen sie nicht mehr
    d.click("weiter")
    assert not d.first_try.is_running
    d.click("neu")  # aus den Einstellungen
    assert bild(d)["schritt"] == "mikrofon" and bild(d)["hoert"] and bild(d)["stand"] == {}


def test_dauert_der_satz_zu_lange_bietet_er_das_kleinere_modell_an_und_wechselt_nie_still(neu, monkeypatch):
    d, geladen = neu(), []
    monkeypatch.setitem(sys.modules, "faster_whisper", N(WhisperModel=lambda modell, **kw: geladen.append(modell) or modell))
    d.click("weiter")
    d._recognition_too_slow(9.0)  # zwei langsame Sätze: Bisher wechselte er da von selbst
    d.sagt("Heute gehe ich noch einkaufen", 6.2)
    assert geladen == [] and (b := bild(d))["langsam"] and b["kleiner"] == {"name": "base", "mb": 148, "neu": True} and b["dauer"] == 6.2
    d.click("kleiner")
    warte_bis(lambda: bild(d)["laedt"] is None and bild(d)["vorher"] == 6.2)
    assert geladen == ["base"] and d.ear.recogniser == "base" and configuration.read(configuration.ROOT)["ohr"]["modell_cpu"] == "base" and bild(d)["gehoert"] == ""  # "Und jetzt nochmals denselben Satz"
    d.sagt("Heute gehe ich noch einkaufen", 5.0)
    assert (b := bild(d))["langsam"] and b["kleiner"] is None and b["kleinstes"] and b["dauer"] == 5.0


def test_so_lassen_gilt_auch_spaeter(neu, monkeypatch):
    d, geladen = neu(), []
    monkeypatch.setitem(sys.modules, "faster_whisper", N(WhisperModel=lambda modell, **kw: geladen.append(modell)))
    d.click("weiter")
    d.sagt("Heute gehe ich noch einkaufen", 6.2)
    d.click("so_lassen")
    assert bild(d)["kleiner"] is None
    d.click("spaeter")
    d._recognition_too_slow(9.0)
    time.sleep(0.1)
    assert geladen == [] and d.config["ohr"].get("modell_cpu", "small") == "small"


def test_stopp_geht_immer_und_vorausdenken_nie(neu):
    d = neu()
    d.click("weiter")
    d.key[0] = True
    assert d.can_think_ahead() is False  # dafür ginge ein Bild des Bildschirms hinaus
    d.key[0] = False
    halt = []
    d.emergency_stop = lambda *a, **kw: halt.append(1)
    d.sagt("Stopp")
    assert halt and bild(d)["gehoert"] == ""


@pytest.mark.parametrize("satz", ["Nein", "Nicht senden", "Warte"])
def test_ein_countdown_hoert_auch_waehrend_der_schritte(neu, satz):
    """Aus den Einstellungen geöffnet, während ein Auftrag läuft: Vorher schluckte der Schritt das "Nein", die Karte lief ab, und die Nachricht ging hinaus."""
    d, aus = neu(), []
    d.click("geh", "sprechen")
    d.approval_card.talking = lambda: False
    faden = threading.Thread(target=lambda: aus.append(d.approval_card.countdown("Klick Knopf 'Senden' (senden)", "Outlook", "Hallo", seconds=1.0)))
    faden.start()
    warte_bis(lambda: d.approval_card.counting)
    assert bild(d)["arbeitet"]
    d.sagt(satz, 0.1, taste=False)
    faden.join(8)  # bei "Warte" bleibt die Karte stehen, bis sie verfällt
    assert aus == [False] and bild(d)["gehoert"] == "" and not bild(d)["arbeitet"]


@pytest.mark.parametrize("satz, ja", [("Ja", True), ("Abschicken", True), ("Nein", False)])
def test_eine_wartende_karte_bekommt_ihre_antwort_auch_waehrend_der_schritte(neu, satz, ja):
    d, aus = neu(), []
    d.click("geh", "stimme")
    d.approval_card.wait_s, d.approval_card.second_thoughts_s = 5, 0
    faden = threading.Thread(target=lambda: aus.append(d.approval_card.ask("Klick Knopf 'Senden' (senden)", "Outlook", "Hallo", easy=True)))
    faden.start()
    warte_bis(lambda: d.approval_card.open)
    time.sleep(0.2)
    d.sagt(satz, 0.1)
    faden.join(8)
    assert aus == [ja]


def test_solange_ein_auftrag_laeuft_gilt_jeder_satz_ihm(neu):
    d, schluss, dran = neu(), threading.Event(), []
    d.click("weiter")
    d.work = threading.Thread(target=schluss.wait, daemon=True)
    d.work.start()
    d._handle_sentence = lambda text, *a: dran.append(text)
    d.warte(25)
    assert bild(d)["arbeitet"] and bild(d)["grund"] == ""  # es klemmt nichts, er ist nur an etwas dran
    d.sagt("Nimm lieber die zweite")
    assert dran == ["Nimm lieber die zweite"] and bild(d)["gehoert"] == ""
    schluss.set()
    d.work.join(2)
    d.sagt("Heute gehe ich noch einkaufen")
    assert len(dran) == 1 and bild(d)["gehoert"] == "Heute gehe ich noch einkaufen"


def test_im_dritten_schritt_verschwindet_kein_satz(neu):
    d = neu()
    d.click("geh", "stimme")
    d.sagt("Öffne Spotify")
    assert not d.apps.auf and (b := bild(d))["gehoert"] == "Öffne Spotify" and b["grund"] == "hier_nicht" and b["schritt"] == "stimme"
    assert [z for z in d.log.lines if z.get("was") == "gehoert"][-1]["laenge"] == len("Öffne Spotify")
    d.click("hoeren")
    warte_bis(lambda: bild(d)["gespielt"])
    assert bild(d)["gehoert"] == ""
    d.sagt("Nein, ich habe nichts gehört")  # auf "Haben Sie mich gehört?"
    assert bild(d)["grund"] == "nicht_gehoert" and bild(d)["schritt"] == "stimme"
    d.click("hoeren")
    warte_bis(lambda: bild(d)["gespielt"])
    d.sagt("Ja, ich habe dich gehört")
    assert bild(d)["schritt"] == "fertig" and bild(d)["stand"]["stimme"] == "gut" and bild(d)["gehoert"] == ""


def test_laesst_sich_das_kleinere_modell_nicht_laden_steht_es_da(neu, monkeypatch):
    d = neu()

    def kein_netz(*a, **kw): raise OSError("kein Netz")
    monkeypatch.setitem(sys.modules, "faster_whisper", N(WhisperModel=kein_netz))
    d.click("weiter")
    d.sagt("Heute gehe ich noch einkaufen", 6.2)
    d.click("kleiner")
    warte_bis(lambda: bild(d)["grund"] == "netz")
    assert bild(d)["laedt"] is None and bild(d)["kleiner"] and bild(d)["gehoert"]
    d.click("so_lassen")
    assert bild(d)["grund"] == "" and bild(d)["kleiner"] is None


@pytest.mark.parametrize("wie", [("weiter",) * 4, ("spaeter", "weiter")])
def test_wohin_die_bilder_gehen_steht_da_bevor_eines_hinausgeht(neu, wie):
    """Vorher stand es nur im freiwilligen Gespräch, und das erste ging schon beim ersten Druck auf die Taste hinaus."""
    d = neu()
    d.way, d.config["gehirn"]["weg"], d.circles, d.is_persistent = "abo", "abo", N(has_any=lambda: False), lambda: False
    d.ways = {"abo": N(can_think_ahead=lambda: True)}
    assert not d.can_think_ahead()
    gezeigt = []
    for tat in wie:
        d.click(tat)
        gezeigt.append((bild(d).get("schritt"), bild(d).get("bilder")))
    assert ("fertig", "frueh") in gezeigt and not d.first_try.is_running and d.can_think_ahead()


def test_wer_das_fenster_schliesst_liest_es_an_der_figur(neu):
    d, blasen = neu(), []
    d.way, d.circles, d.is_persistent = "abo", N(has_any=lambda: False), lambda: False
    d.ways, d.bubble = {"abo": N(can_think_ahead=lambda: True)}, lambda t, **kw: blasen.append(t)
    d.click("fort")
    assert not d.can_think_ahead()
    d.sagt("Öffne Spotify")
    assert d.apps.auf == ["spotify"] and sum("Bilder Ihres Bildschirms an Anthropic" in t for t in blasen) == 1
    warte_bis(d.can_think_ahead)  # der Auftrag ist fertig
    d.click("weg")
    assert sum("Anthropic" in t for t in blasen) == 1


@pytest.mark.parametrize("wie", [("weiter",) * 4, ("spaeter", "weiter")])
def test_ein_gesperrtes_mikrofon_beendet_ihn_auch_nach_den_schritten_nicht(neu, monkeypatch, wie):
    """Vorher ging er Sekunden nach "Los geht es" aus, und beim nächsten Start gab es den Knopf zur Einstellung nicht mehr."""
    from morph import __main__ as haupt
    from morph.audio import audio_inputs
    d, erlaubt, blasen, offen = neu(hoert=False), threading.Event(), [], []

    def start():
        if not erlaubt.is_set():
            raise RuntimeError("PortAudioError")
    d.ear.start, d.bubble = start, lambda t, **kw: blasen.append(t)
    d.ear._closed, d.ear.last_block, d.ear.deaf = False, None, lambda: hearing.Ear.deaf(d.ear)
    schlaf = time.sleep
    monkeypatch.setattr(audio_inputs, "connected_inputs", lambda: (("Mikrofonarray",), "Mikrofonarray"))
    monkeypatch.setattr(audio_inputs, "read_anew", lambda: None)
    monkeypatch.setattr(haupt.time, "sleep", lambda s: schlaf(min(s, 0.02)))
    monkeypatch.setattr("morph.app.introduction.open_microphone_settings", lambda d: offen.append(1))
    faden = threading.Thread(target=d._wait_for_microphone, daemon=True)
    faden.start()
    warte_bis(lambda: bild(d)["grund"] == "gesperrt")
    for tat in wie:
        d.click(tat)
    warte_bis(lambda: blasen)
    schlaf(0.2)
    assert faden.is_alive() and len(blasen) == 1 and "RuntimeError" not in blasen[0]
    lage = d.for_app.status()
    assert lage["zustand"] == "ruht" and lage["mikrofon"] == "fehlt" and lage["gesperrt"]
    d.click("einstellung")  # der Knopf auf der Startseite
    assert offen == [1]
    d.click("neu")  # aus den Einstellungen: Auch jetzt behauptet er nicht, dass er hört
    assert bild(d)["grund"] == "gesperrt" and not bild(d)["hoert"]
    erlaubt.set()
    faden.join(3)
    assert not faden.is_alive() and not d.ear.missing and "gesperrt" not in d.for_app.status()


def test_was_klemmt_steht_da(neu):
    d = neu()
    d.warte(10)
    assert bild(d)["grund"] == "still"
    reden(d)
    assert bild(d)["grund"] == ""
    d.click("weiter")
    d.warte(22)
    assert bild(d)["grund"] == "keine_taste"
    d.first_try.key_was_silent()
    assert bild(d)["grund"] == "stumm"
    assert d.first_try.key_was_unclear() and bild(d)["grund"] == "undeutlich"
    d.sagt("Morph, wie spät ist es?", taste=False)
    assert bild(d)["grund"] == "ohne_taste" and bild(d)["gehoert"] == ""
    assert d.first_try.no_microphone("gesperrt") and bild(d)["grund"] == "gesperrt"


def test_ein_anderes_mikrofon_muss_er_auch_erst_hoeren(neu):
    d = neu()
    reden(d)
    assert bild(d)["stand"]["mikrofon"] == "gut"
    d.config["ohr"]["mikrofon"] = "Rode"  # auf der Seite gewählt (settings_catalog.change)
    d.warte(0.5)
    assert "mikrofon" not in bild(d)["stand"]
    reden(d)
    assert bild(d)["stand"]["mikrofon"] == "gut"


def test_auch_schon_beim_reden_beginnt_nichts(neu, monkeypatch):
    """Mit einer Grafikkarte öffnet er sonst schon ein Programm, während der Satz noch läuft (head_start.py)."""
    d, teile = neu(), []
    monkeypatch.setattr(type(d), "early_start", N(partial=lambda *a: teile.append(a)))
    d._early_part("Öffne Spotify und dann", True, False, 3)
    assert teile == []
    d.click("spaeter")
    d._early_part("Öffne Spotify und dann", True, False, 4)
    assert len(teile) == 1


def test_das_fenster_der_app_geht_dafuer_auf_und_merkt_sich_den_stand():
    from morph.app.app_window import PAGES, ACTIONS, Mediator
    v, seite = Mediator(lambda art, daten: True, lambda was, n: None, dict, lambda ms, tut: None), []
    v.js = seite.append
    assert v.from_core("erstprobe", {"schritt": "mikrofon", "stand": {}}) is True and v.first_page() == ("erstprobe", "")  # die Seite lädt erst: Dort beginnt sie
    v.from_page('APP:{"art":"bereit"}')
    assert seite[-1] == {"art": "erstprobe", "schritt": "mikrofon", "stand": {}}
    assert v.from_core("erstprobe", {"schritt": "sprechen", "stand": {}}) is False and seite[-1]["schritt"] == "sprechen"
    assert v.from_core("erstprobe", {"schritt": ""}) is False and v.first_start_page == "" and seite[-1] == {"art": "erstprobe", "schritt": ""}
    assert "erstprobe" in PAGES and "erstprobe" in ACTIONS


def test_ohne_fenster_beginnt_das_gespraech(neu):
    d = neu(fenster=False)
    d.sagt("Öffne Spotify")
    assert d.apps.auf == ["spotify"]  # niemand sieht die Schritte, also ist es ein Auftrag
    d.warte(first_try.WINDOW_TIMEOUT_S + 2)
    assert not d.first_try.is_running and d.introduction.step == "hallo" and d.bilder[-1] == {}  # die App vergisst den Schritt, falls die Seite doch noch kommt


def test_wer_ihn_kennt_sieht_es_nicht_und_ohne_weg_kommt_danach_die_frage(neu, tmp_path):
    d = neu()
    d.missing_connection = "api"
    assert bild(d)["denken"]
    for _ in range(4):
        d.click("weiter")
    assert d.introduction.step == "denken" and d.introduction.is_single_question
    assert not d.first_try.at_startup()  # beim nächsten Start
    anderer = first_try.FirstTry(d, tmp_path / "x" / "erstprobe.json", lambda b: None, uses_thread=False)
    (tmp_path / "x").mkdir()
    (tmp_path / "x" / "protokoll-2026-01.jsonl").write_text('{"ereignis": "satz"}\n')
    d.introduction.file = None
    assert not anderer.at_startup()


def test_vom_schluss_ins_gespraech_und_die_taste_kennt_er_schon(neu):
    d = neu()
    d.click("weiter")
    d.sagt("Guten Morgen")
    d.click("weiter")
    d.click("weiter")
    d.click("kennenlernen")
    assert not d.first_try.is_running and d.introduction.step == "name"
