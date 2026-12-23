"""Ein Ja ohne Sprechtaste: "Morph, mach es trotzdem" gibt eine wartende Karte frei, solange am PC nichts läuft, was reden könnte. Musik darf laufen."""
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
import test_ja as tj  # noqa: E402
import test_weckwort_countdown as twc  # noqa: E402
from dirigent import konfig, ton  # noqa: E402
from dirigent.pfoertner import Lage  # noqa: E402
from dirigent.weiche import ja_mit_namen  # noqa: E402

NAMEN = {1: "python.exe", 7: "spotify.exe", 8: "brave.exe", 9: "zoom.exe", 10: "vlc.exe", 11: ""}
BROWSER = ("brave.exe", "chrome.exe")


def horcher(laut, fenster=(), kaputt=False):
    """laut: Prozessnummern, die gerade Ton machen, oder ein Aufruf, der sie nennt."""
    @contextmanager
    def sitzungen():
        if kaputt:
            raise OSError("kein Ton")
        yield lambda: [(p, 0.2) for p in (laut() if callable(laut) else laut)] + [(99, 0.0)]
    return ton.Horcher(sitzungen, lambda pid: NAMEN.get(pid, ""), lambda: [N(prozess="Brave.exe", titel=t) for t in fenster], lambda: {1}, BROWSER)


def hoere(h, sekunden=0.3):
    with h.waehrend():
        time.sleep(0.15)
        ab = time.monotonic()
        time.sleep(sekunden)
        return h.seit(ab)


@pytest.mark.parametrize("laut, fenster, soll", [
    ([], (), ("still", "")), ([1], (), ("still", "")), ([0], (), ("still", "")),  # nichts, die eigene Stimme, ein Klang von Windows
    ([7], (), ("musik", "spotify.exe")), ([8], ("Titel • Band | Spotify - Brave",), ("titel", "brave.exe")), ([8], ("Lied - YouTube Music - Brave",), ("titel", "brave.exe")),  # die Adresse: test_angriffe
    ([8], ("Vorlesung 5 - YouTube - Brave",), ("ton", "brave.exe")), ([8], ("Spotify erklärt - YouTube - Brave",), ("ton", "brave.exe")), ([8], ("Spotify - YouTube - Brave",), ("ton", "brave.exe")),
    ([8], ("Lied - YouTube Music - Brave", "Vorlesung - YouTube - Brave"), ("ton", "brave.exe")), ([8], (), ("ton", "brave.exe")),
    ([9], (), ("ton", "zoom.exe")), ([10], (), ("ton", "vlc.exe")), ([7, 9], (), ("ton", "zoom.exe")), ([11], (), ("unbekannt", ""))])
def test_wer_macht_ton(laut, fenster, soll):
    assert hoere(horcher(laut, fenster)) == soll


def test_was_vor_dem_satz_klang_stoert_nicht_mehr():
    start = time.monotonic()
    h = horcher(lambda: [9] if time.monotonic() - start < 0.2 else [])
    with h.waehrend():
        time.sleep(1.1)
        ab = time.monotonic()
        time.sleep(0.2)
        assert h.seit(ab) == ("still", "") and h.seit(start + 0.1) == ("ton", "zoom.exe")


def test_im_zweifel_unbekannt():
    assert hoere(horcher([], kaputt=True)) == ("unbekannt", "")
    h = horcher([])
    assert h.seit(time.monotonic()) == ("unbekannt", "")  # niemand hörte mit
    with h.waehrend():
        time.sleep(0.2)
        assert h.seit(time.monotonic() - 5) == ("unbekannt", "")  # der Satz begann vor der Karte


@pytest.mark.parametrize("satz", ["mach es trotzdem", "Ja, mach", "Schick es ab.", "Ja, mach das bitte", "Do it anyway", "Yes, do it"])
def test_ein_klarer_satz(satz):
    assert ja_mit_namen(satz)


@pytest.mark.parametrize("satz", ["Ja", "Okay", "Passt", "Mach es trotzdem?", "Mach es trotzdem nicht", "Schick das an Tom", "abschike", "Sieht gut aus", "Send"])
def test_kein_klarer_satz(satz):
    assert not ja_mit_namen(satz)


# -- Im Hauptprogramm ----------------------------------------------------------------------------------------------------------------
def programm(laut=(), **mehr):
    """Eine Karte steht, seit einer Sekunde wird mitgehört; er beginnt eben zu reden."""
    d = twc.dirigent(modus=mehr.get("modus"))
    h = N(seit=lambda wann: laut or ("still", ""))
    d.freigabe = N(offen=True, geht_ohne_taste=mehr.get("geht", True), seit=time.monotonic() - 1.0, horcher=h, tastenname="die rechte Umschalttaste", zaehlt=False, hinaus=mehr.get("hinaus", True))
    d.ohr = N(begonnen={5: time.monotonic() - mehr.get("vor", 0.5)}, hallt=lambda: mehr.get("hallt", False), ins_wort=())
    d.satz(mehr.get("satz", "Dirigent, mach es trotzdem"), mehr.get("taste", False), eigen=mehr.get("eigen", False), nr=5)
    post = []
    while not d.freigabe_post.empty():
        post.append(d.freigabe_post.get()[:2])
    return post, d.mund.gesagt


def test_mach_es_trotzdem_gibt_frei_wenn_nichts_laeuft_oder_nur_musik():
    assert programm()[0] == [("abschicken", True)] and programm(("musik", "spotify.exe"))[0] == [("abschicken", True)]
    assert programm(modus="immer")[0] == [("abschicken", True)]  # auch dort braucht es das Weckwort


def test_laeuft_ein_video_sagt_er_was_hilft():
    post, gesagt = programm(("ton", "brave.exe"))
    assert post == [] and gesagt == ["Da läuft etwas in Brave. Bitte dafür kurz die rechte Umschalttaste halten."]
    post, gesagt = programm(("unbekannt", ""))
    assert post == [] and "weiss nicht" in gesagt[0]


@pytest.mark.parametrize("mehr", [
    {"satz": "Ja, mach"}, {"satz": "Mach es trotzdem"}, {"satz": "Dirigent, ja"}, {"satz": "Dirigent, mach es trotzdem?"},  # ohne Weckwort, nicht klar, eine Frage
    {"satz": "Mach es trotzdem", "modus": "immer"}, {"eigen": True}, {"hallt": True}, {"vor": 3.0}, {"geht": False}])  # die eigene Stimme, vor der Karte begonnen, eine Karte, die es nie darf
def test_angriff_das_gibt_nie_frei(mehr):
    assert not any(taste for _, taste in programm(**mehr)[0])


def test_welche_karten_es_nie_duerfen():
    def karte_fuer(lage, aktion="left_click", satz="Tu was", **mehr):
        w = tj.werk(satz, "claude-sonnet-5-5", taste=False)
        w.ohne_taste = lambda: True
        gesehen = []
        w.freigabe.frage = lambda *a, leicht=False, ohne_taste=False: gesehen.append(ohne_taste) or False
        w.haende.fokus = lage
        if aktion == "left_click":
            tj.klick(w, lage)
        else:
            w.runde([at.ruf(aktion, True, **mehr)])
        return gesehen
    assert karte_fuer(Lage("chrome.exe", "Gmail", "Senden", "button")) == [True] and karte_fuer(Lage("chrome.exe", "GitHub", "Commit changes", "button")) == ["bleibt hier"]
    for lage in (Lage("chrome.exe", "x", "Löschen", "button"), Lage("chrome.exe", "x", "Installieren", "button"), Lage("chrome.exe", "x", "Nicht speichern", "button")):
        assert karte_fuer(lage) == [False]
    assert karte_fuer(Lage("WindowsTerminal.exe", "x", "x", "text"), "type", text="git pull\n") == [False]
    assert karte_fuer(Lage("explorer.exe", "x", "setup.exe", "listitem"), "key", text="Return") == [False]
    assert karte_fuer(Lage("chrome.exe", "Shop", "Jetzt bezahlen", "button")) == []  # verboten, nicht einmal eine Karte


@pytest.mark.parametrize("was", ["nachgeholt", "dauer", "chat"])
def test_nie_fuer_vorgemerktes_lange_auftraege_und_chats(was):
    d = twc.dirigent()
    assert d.darf_ohne_taste()
    if was == "nachgeholt":
        d.alltag.nachgeholt = True
    elif was == "dauer":
        d.dauer = N(laeuft=True, modus=True, stand=N(nein=[]))
    else:
        d.chat.vom_chat = True
    assert not d.darf_ohne_taste()


def test_die_karte_hoert_nur_mit_solange_sie_wartet():
    from dirigent.freigabe import Freigabe
    import queue
    import threading
    from dirigent.protokoll import Protokoll
    stand, b = [], at.Buehne()

    @contextmanager
    def waehrend():
        stand.append("an")
        yield
        stand.append("aus")
    f = Freigabe(b, at.Mund(), queue.Queue(), lambda: False, threading.Event(), 0.2, 0.1, Protokoll(None))
    f.horcher, f.weckname = N(waehrend=waehrend), lambda: "Morph"
    assert f.frage("Abschicken", "x", "y", leicht=True, ohne_taste=True) is False
    assert stand == ["an", "aus"] and not f.geht_ohne_taste and "«Morph, mach es trotzdem»" in b.post[0]["hinweis"]
    f.frage("Abschicken", "x", "y", leicht=True)
    assert len(stand) == 2 and "trotzdem" not in b.post[-2]["hinweis"]


def test_oeffentlich_aus_und_nur_ausdruecklich_an():
    import tomllib
    f = konfig.ja_ohne_taste
    assert not f({}) and not f({"freigabe": {}}) and not f({"freigabe": {"ja_ohne_taste": "true"}}) and f({"freigabe": {"ja_ohne_taste": True}})
    vorlage = konfig.WURZEL / "werkbank" / "oeffentlich" / "einstellungen.toml"
    if vorlage.exists():
        assert tomllib.loads(vorlage.read_text(encoding="utf-8"))["freigabe"]["ja_ohne_taste"] is False
