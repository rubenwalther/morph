"""des Nutzers Liste aus dem Test mit einem Kollegen (23.12.2026): "Memory is almost full, warum wird nicht gesagt." Er sagt jetzt, dass es der Arbeitsspeicher des PCs ist, wer am meisten
braucht, auch wenn er es selbst ist, und bietet an, ein Programm zu schliessen."""
import time
from types import SimpleNamespace as N

import pytest

from morph.self_checks import memory_watch as sp
from morph.common import texts
from morph.self_checks.memory_watch import GB, ITSELF, MODEL, Measured, Consumer, the_largest, consumers, to_close
from morph.language.understanding import understand
from test_alltag import antwort, bau, blasen, sagen  # noqa: F401
from program_parts import main_source, replace_in_main  # noqa: E402

# (Nummer, Vater, Datei, GB)
LAUFEN = [(4, 0, "System", 0.1), (50, 4, "svchost.exe", 2.5), (60, 4, "dwm.exe", 1.2),
          (100, 60, "chrome.exe", 0.6), (101, 100, "chrome.exe", 2.5), (102, 100, "chrome.exe", 3.0), (200, 60, "ms-teams.exe", 0.4), (201, 200, "msedgewebview2.exe", 0.9), (202, 201, "msedgewebview2.exe", 0.8),
          (300, 60, "python.exe", 0.9), (301, 300, "QtWebEngineProcess.exe", 0.4), (302, 300, "claude.exe", 0.5), (303, 300, "chrome.exe", 0.7), (304, 300, "Spotify.exe", 0.3), (400, 60, "ollama.exe", 0.1), (401, 400, "ollama_llama_server.exe", 1.4),
          (500, 60, "WINWORD.EXE", 0.5), (600, 60, "bitwarden.exe", 0.4)]


def liste(laufen=LAUFEN):
    gb = {p: g for p, _, _, g in laufen}
    return consumers(lambda: [(p, e, n) for p, e, n, _ in laufen], lambda p: int(gb[p] * GB), 300, lambda p: r"C:\ms-playwright\chrome.exe" if p == 303 else "")


@pytest.fixture(autouse=True)
def deutsch(monkeypatch):
    texts.set_language("de")
    replace_in_main(monkeypatch, "CLOSING_S", 0.3)
    yield
    texts.set_language("de")


def test_ein_programm_ist_eines_mit_allem_was_dazugehoert():
    da = {(v.name, v.kind): round(v.gb, 1) for v in liste()}
    assert da[("Chrome", "programm")] == 6.1  # alle seine Prozesse, nicht das Chromium der Helfer
    assert da[("Teams", "programm")] == 2.1  # was darin als Webseite läuft, zählt zu Teams
    assert next(g for (_, art), g in da.items() if art == ITSELF) == 2.5  # Figur, Claude Code, Helfer
    assert next(g for (_, art), g in da.items() if art == MODEL) == 1.5 and da[("Spotify", "programm")] == 0.3  # von Morph geöffnet, aber nicht Morph
    assert not any(n.lower().startswith(("svchost", "system", "dwm")) for n, _ in da)  # dagegen kann der Nutzer nichts tun
    assert [v.name or v.kind for v in the_largest(liste())] == ["Chrome", "ich", "Teams"]


@pytest.mark.parametrize("exe, name", [("chrome", "Chrome"), ("ms-teams", "Teams"), ("code", "VS Code"), ("winword", "Word"), ("vmmemwsl", "Linux (WSL)"), ("blender", "Blender"), ("rider64", "Rider"), ("some_tool", "Some Tool")])
def test_alltagsnamen(exe, name):
    assert Consumer(exe, 1).name == name


def fenster(*exen):
    return [N(process=e, title=e.split(".")[0], hwnd=i, minimized=False) for i, e in enumerate(exen, 1)]


def test_was_er_zu_schliessen_anbietet():
    offen, l = fenster("chrome.exe", "ms-teams.exe", "WINWORD.EXE", "WindowsTerminal.exe", "bitwarden.exe"), liste()
    assert to_close(l, offen).exe == "chrome"
    assert to_close(l, offen, "chrome.exe").exe == "ms-teams"  # nicht das, womit er gerade arbeitet
    assert to_close([v for v in l if v.exe != "ms-teams"], offen, "chrome.exe").exe == "chrome"  # Word brächte fast nichts
    assert to_close(l, fenster("bitwarden.exe"), is_blocked=lambda f: True) is None and to_close(l, []) is None
    assert to_close([Consumer("windowsterminal", 3)], offen, never={"windowsterminal.exe"}) is None
    assert to_close([Consumer("", 9, ITSELF), Consumer("ollama", 8, MODEL)], offen) is None  # nie sich selbst


@pytest.fixture
def d(bau, monkeypatch):  # noqa: F811
    d = bau()
    d.hands.open = fenster("chrome.exe", "chrome.exe", "ms-teams.exe")
    d.hands.vorn = N(process="notepad.exe", title="Editor", element="", role="", password=False, readable=True, visible="", value="")
    d.frei_gb = [0.6]
    monkeypatch.setattr(sp, "consumers", lambda: liste())
    monkeypatch.setattr(sp, "measure", lambda: Measured(d.frei_gb[0], 16.0, 9.0))
    return d


KNAPP = Measured(0.6, 16.0, 9.0)


def test_die_meldung_nennt_den_pc_und_den_grund(d):
    assert d._say_memory("voll", KNAPP) is True
    assert blasen(d) == "Der Arbeitsspeicher Ihres PCs ist fast voll, noch 0.6 GB frei. Am meisten brauchen Chrome (6.1 GB), ich selbst (2.5 GB) und Teams (2.1 GB). Soll ich Chrome schliessen?"
    assert d.voice.said == [] and d.zu == []  # still, und geschlossen wird nichts von selbst


def test_auf_englisch_ist_klar_wessen_speicher(d):
    """"Memory is almost full" klang nach seinem eigenen."""
    texts.set_language("en")
    d._say_memory("voll", KNAPP)
    assert blasen(d) == "Your PC is almost out of RAM, 0.6 GB left. The biggest users are Chrome (6.1 GB), me (2.5 GB) and Teams (2.1 GB). Shall I close Chrome?"
    assert not [k for k, (_, en) in texts.TEXTS.items() if k.startswith(("speicher.", "tempo.speicher")) and "memory" in en.lower()]


@pytest.mark.parametrize("satz, taste", [("Ja", True), ("Ja, mach das", True), ("Yes", True), ("Morph, ja", False)])
def test_erst_nach_dem_ja_geht_es_zu_und_so_dass_es_noch_fragen_kann(d, satz, taste):
    d._say_memory("voll", KNAPP)
    alt = d.windows.close_window
    d.windows.close_window = lambda h: (alt(h), setattr(d.hands, "open", [f for f in d.hands.open if f.hwnd != h]))
    d.frei_gb[0] = 6.4
    sagen(d, satz, taste=taste)
    assert d.zu == [1, 2]  # beide Fenster, jedes wie mit dem X (windows.close_window ist WM_CLOSE)
    warte_auf(lambda: d.voice.said)
    assert "Chrome" in d.voice.said[-1] and not d.claude.auftraege


def test_das_x_ist_wirklich_das_x():
    from pathlib import Path
    quelle = (Path(sp.__file__).parent.parent / "desktop" / "windows.py").read_text(encoding="utf-8").split("def close_window")[1].split("\ndef ")[0]
    assert "0x0010" in quelle and "Terminate" not in quelle
    assert "TerminateProcess" not in Path(sp.__file__).read_text(encoding="utf-8") and "taskkill" not in main_source()


def warte_auf(was, s=3.0):
    ende = time.monotonic() + s
    while not was() and time.monotonic() < ende:
        time.sleep(.02)
    assert was()


def test_fragt_das_programm_noch_nach_sagt_er_es(d):
    d._say_memory("voll", KNAPP)
    sagen(d, "Ja")
    warte_auf(lambda: d.voice.said)
    assert d.voice.said[-1] == "Chrome ist noch offen und fragt vermutlich, ob es speichern soll. Bitte sehen Sie kurz hin."


def test_laeuft_es_im_hintergrund_weiter_behauptet_er_nichts_anderes(d):
    d._say_memory("voll", KNAPP)
    d.windows.close_window = lambda h: setattr(d.hands, "open", [])
    sagen(d, "Ja")
    warte_auf(lambda: d.voice.said)
    assert d.voice.said[-1].startswith("Das Fenster ist zu, aber Chrome läuft im Hintergrund weiter.")


@pytest.mark.parametrize("satz", ["Nein", "Nein danke", "Lass es"])
def test_ein_nein_schliesst_nichts(d, satz):
    d._say_memory("voll", KNAPP)
    sagen(d, satz)
    sagen(d, "Ja")
    assert d.zu == []


def test_ein_ja_aus_dem_zimmer_schliesst_nichts(d):
    d._say_memory("voll", KNAPP)
    d.take_sentence("Ja", False)
    d.take_sentence("Ja, genau", False)
    assert d.zu == []


@pytest.mark.parametrize("satz", ["Warum?", "Und warum das denn?", "Wieso?", "Why?", "Was braucht so viel?", "How come?"])
def test_warum_beantwortet_er_ohne_claude_und_fragt_weiter(d, satz):
    d._say_memory("voll", KNAPP)
    sagen(d, satz)
    assert not d.claude.auftraege and d.voice.said == ["Ihr PC hat 16 GB Arbeitsspeicher, davon sind noch 0.6 frei. Am meisten brauchen Chrome (6.1 GB), ich selbst (2.5 GB) und Teams (2.1 GB). "
                                                       "Bei mir sind es die Figur, die Spracherkennung und Claude Code. Soll ich Chrome schliessen?"]
    sagen(d, "Ja")
    assert d.zu == [1, 2]


@pytest.mark.parametrize("satz", ["Was heisst das?", "Was heißt das jetzt mit dem Speicher?", "Was bedeutet das denn?", "Welcher Speicher?", "Und was soll ich jetzt tun?", "What does that mean?", "Which memory?", "What should I do about it?", "Morph, was meinst du damit?"])
def test_auch_was_das_heisst(d, satz):
    d._say_memory("voll", KNAPP)
    sagen(d, satz)
    assert not d.claude.auftraege and d.voice.said[0].startswith(("Im Arbeitsspeicher liegt alles, was gerade offen ist.", "RAM holds everything")) and d.voice.said[0].endswith(("Soll ich Chrome schliessen?", "Shall I close Chrome?"))


def bekommt(d, *saetze):
    """Was Claude beim letzten dieser Aufträge zu lesen bekommt."""
    da, strom = [], d.claude.stream
    d.claude.stream = lambda messages, **kw: (da.append(messages[0]["content"][-1]["text"]), strom(messages, **kw))[1]
    sagen(d, *saetze)
    return da[-1]


def test_fragt_er_anders_nach_weiss_claude_was_dastand(d):
    """Die Meldung steht nur in der Blase. Der echte Claude riet sonst: "Ich vermute, Gmail"."""
    sagen(d, "Rechne 12 mal 13")
    d._say_memory("voll", KNAPP)
    text = bekommt(d, "Hängt das mit meinem langsamen Browser zusammen?")
    assert "Eben fragten Sie den Nutzer: «Der Arbeitsspeicher Ihres PCs ist fast voll, noch 0.6 GB frei." in text
    assert "Eben fragten" not in bekommt(d, "Rechne 3 mal 4")  # nur dem nächsten


def test_nach_drei_minuten_meint_er_wohl_etwas_anderes(d):
    d._say_memory("voll", KNAPP)
    d._memory_shown = (d._memory_shown[0], time.monotonic() - 200, d._memory_shown[2])
    assert "Eben zeigten" not in bekommt(d, "Was heisst das?")


def test_ohne_meldung_heisst_was_heisst_das_was_es_immer_hiess(d):
    sagen(d, "Was heisst das?")
    assert d.claude.auftraege == ["Was heisst das?"]


def test_warum_meint_sonst_was_es_immer_meinte(d):
    sagen(d, "Warum?")
    assert d.claude.auftraege == ["Warum?"]
    d._say_memory("voll", KNAPP)
    sagen(d, "Rechne 12 mal 13")  # danach geht es nicht mehr um den Speicher
    sagen(d, "Warum?")
    assert d.claude.auftraege == ["Warum?", "Rechne 12 mal 13", "Warum?"]


@pytest.mark.parametrize("satz", ["Warum ist der Arbeitsspeicher voll?", "Was braucht so viel Speicher?", "What is using my RAM?", "Why is memory almost full?", "Which programs use the most memory?", "Why is my RAM full?", "What's using all my RAM?"])
def test_die_ganze_frage_geht_jederzeit(d, satz):
    assert understand(satz).parts == ("warum",) or satz == "What's using all my RAM?"
    sagen(d, satz)
    assert not d.claude.auftraege and "Chrome (6.1 GB)" in d.voice.said[-1]


@pytest.mark.parametrize("satz", ["Was braucht so viel Speicher auf C", "Warum ist mein Postfach voll?", "Why is my inbox full?", "What is using my camera?"])
def test_anderes_geht_an_claude(satz):
    assert understand(satz).kind == "frei"


def test_arbeitet_er_gerade_fragt_er_erst_danach(d):
    """Ein "Ja" mitten im Auftrag gälte sonst vielleicht etwas anderem."""
    d.is_busy = lambda: True
    assert d._say_memory("voll", KNAPP) is False and "Soll ich" not in blasen(d) and "Chrome (6.1 GB)" in blasen(d) and d.everyday.offer is None
    zahl = len(d.stage.post)
    assert d._say_memory("voll", KNAPP) is False and len(d.stage.post) == zahl  # nicht alle drei Sekunden dasselbe
    del d.is_busy
    assert d._say_memory("voll", KNAPP) is True and blasen(d).endswith("Soll ich Chrome schliessen?")


def test_der_waechter_fragt_nach_bis_es_passt():
    antworten, gesagt = iter([False, False, None, None]), []
    w = sp.MemoryWatch(lambda s, m: None, lambda s, m: gesagt.append(s) or next(antworten), measure=lambda: KNAPP, clock=lambda: 0.0)
    for _ in range(5):
        w.look()
    assert len(gesagt) == 3


def test_ist_er_selbst_der_grund_sagt_er_es(d, monkeypatch):
    monkeypatch.setattr(sp, "consumers", lambda: [Consumer("ollama", 9.0, MODEL), Consumer("", 2.0, ITSELF), Consumer("chrome", 0.2)])
    d._say_memory("voll", KNAPP)
    assert "Am meisten brauchen mein lokales Modell (9.0 GB) und ich selbst (2.0 GB)." in blasen(d) and "Soll ich" not in blasen(d)


def test_nennt_windows_die_fenster_nicht_sagt_er_trotzdem_woran_es_liegt(d):
    d.hands.all_windows = lambda: 1 / 0
    assert d._say_memory("voll", KNAPP) is True and "Chrome (6.1 GB)" in blasen(d) and "Soll ich" not in blasen(d) and d.everyday.offer is None


def test_sagt_windows_nichts_bleibt_die_meldung(d, monkeypatch):
    monkeypatch.setattr(sp, "consumers", lambda: [])
    assert d._say_memory("knapp", KNAPP) is True and blasen(d) == "Der Arbeitsspeicher Ihres PCs wird knapp, noch 0.6 GB frei."


def test_die_blase_teilt_den_satz_nicht_mitten_in_einer_zahl():
    """Auf der echten Seite gesehen: Aus "ich selbst (2.5 GB) und Teams" wurde "5 GB) und Teams (2."."""
    import json
    import shutil
    import subprocess
    from pathlib import Path
    if not shutil.which("node"):
        pytest.skip("ohne node")
    seite = (Path(sp.__file__).parent.parent / "web" / "buehne.js").read_text(encoding="utf-8")
    funktion = seite[seite.index("function splitText("):seite.index("function setWords(")]
    satz = "Der Arbeitsspeicher Ihres PCs ist fast voll, noch 0.6 GB frei. Am meisten brauchen Chrome (6.1 GB), ich selbst (2.5 GB) und Teams (2.1 GB). Soll ich Chrome schliessen?"
    aus = json.loads(subprocess.run(["node", "-e", f"{funktion}; console.log(JSON.stringify(splitText({json.dumps(satz)})))"], capture_output=True, text=True, timeout=20, check=True).stdout)
    assert aus == ["Der Arbeitsspeicher Ihres PCs ist fast voll, noch 0.6 GB frei.", "Am meisten brauchen Chrome (6.1 GB), ich selbst (2.5 GB) und Teams (2.1 GB). Soll ich Chrome schliessen?"]


# -- Die Zahl aus dem Task-Manager -----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("windows, im_ram", [("neu", 700), ("kennt die lange Form nicht", 2600), ("füllt nur die kurze", 2600)])
def test_je_programm_zaehlt_was_wirklich_im_ram_liegt(monkeypatch, windows, im_ram):
    """Der Task-Manager zeigt unter "Prozesse", was vom eigenen Speicher im RAM liegt; er nannte samt dem Ausgelagerten mehr. Ein älteres Windows sagt nur das zweite."""
    def info(griff, z, gross):
        z = z._obj
        if gross != z.cb or windows == "kennt die lange Form nicht" and gross > 80:
            return 0
        z.PrivateUsage = 2600
        if windows == "neu" and gross == 96:
            z.PrivateWorkingSetSize = 700
        return 1
    k = N(OpenProcess=lambda *a: 5, CloseHandle=lambda g: 1, K32GetProcessMemoryInfo=info)
    for n, f in vars(k).items():
        setattr(k, n, type("F", (), {"__call__": staticmethod(f)})())  # ctypes hängt argtypes daran
    monkeypatch.setattr(sp.C, "WinDLL", lambda name, **kw: k, raising=False)
    monkeypatch.setattr(sp.sys, "platform", "win32")
    assert sp._private_bytes(7, in_ram=True) == im_ram and sp._private_bytes(7) == 2600
    monkeypatch.setattr(sp, "_process_list", lambda: [(7, 1, "chrome.exe")])
    assert round(consumers(own_pid=1, path_of=lambda p: "")[0].gb * GB) == im_ram
