"""Was ein aussenstehender Prüfer am 25.12.2026 an Karten und Herkunft angriff und was davon stimmte. Je Punkt ein Angriff, der vorher durchkam. Was nicht stimmte, steht hier nicht: Dafür gibt es schon Tests."""
import os
import queue
import re
import subprocess
import threading
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
import test_ja as tj
from dirigent import befehle, texte, ton, uia
from dirigent.freigabe import Freigabe
from dirigent.pfoertner import FRAGEN, Entscheid, Lage, pruefe
from dirigent.texte import T
from dirigent.verlangt import an_ki
from dirigent.wichtig import Fall, ohne_karte
from test_alltag import antwort, bau, fertig, karten  # noqa: F401
from test_angriffe import fenster_mit
from test_countdown import Mitschrift
from test_karten_wichtig import an_der_karte, rufe, sprich, wie_am_pc, zeilen
from test_nichts_im_weg import CODE, LEET, klickt


@pytest.fixture(autouse=True)
def deutsch():
    texte.setze("de")
    yield
    texte.setze("de")


# -- Laufen lassen ohne Karte: nur, wenn er es verlangt --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["lösch die Funktion ganz unten", "schau dir das Problem an", "öffne das Laufwerk D", "zeig mir die Lösung", "stell die Programmiersprache um", "benenn die Führung um",
                                  "lösch den Test ganz unten", "schau dir den Test an", "öffne den Test", "benenn den Test um", "delete the test file", "rename the run function", "schliess den Test Tab", "schau dir den Lauf von gestern an",
                                  "kannst du den Test löschen", "schau dir die Probe an", "öffne den Ordner Programmieren", "schliess die Programme, die laufen", "switch to test mode", "try to delete the old file", "make a run folder", "führ mich aus dem Ordner raus"])
def test_ein_wort_das_nur_so_anfaengt_laesst_nichts_laufen(bau, satz):  # noqa: F811
    """"lös\\w*" traf auch "lösch": Der Code im Editor lief ohne Karte, obwohl er nur etwas weghaben wollte."""
    assert len(klickt(bau, satz, Lage("Code.exe", CODE, "Run Python File", "button"))) == 1


def test_und_gibt_auch_nichts_ab(bau):  # noqa: F811
    assert len(klickt(bau, "lösch die letzte Zeile", Lage("brave.exe", LEET, "Submit", "button"))) == 1


@pytest.mark.parametrize("satz", ["probier das Skript mal aus", "führ das bitte aus", "debug das", "run the tests", "löse das Problem", "kannst du das bitte mal testen", "lass es laufen",
                                  "kannst du es laufen lassen", "du sollst die Aufgabe lösen", "I want you to test this", "let it run", "could you try it please", "test das mal", "mach es fertig und teste es dann", "bring das zum Laufen"])
def test_verlangt_er_es_bleibt_es_wie_es_war(bau, satz):  # noqa: F811
    assert klickt(bau, satz, Lage("Code.exe", CODE, "Run Python File", "button")) == []


# -- "An Claude oder ChatGPT betrifft es niemand anderen": nur im eigenen Gespräch ---------------------------------------------------------------------
@pytest.mark.parametrize("adresse, titel, ki", [
    ("claude.ai/new", "Claude", True), ("claude.ai", "Claude", True), ("https://claude.ai/chat/7f3-a", "Plan - Claude", True), ("claude.ai/project/01-b", "Uni - Claude", True), ("claude.ai/code/session_1", "Morph - Claude", True),
    ("chatgpt.com/c/68a-1", "ChatGPT", True), ("chatgpt.com/g/g-p-12-uni/c/9", "ChatGPT", True), ("gemini.google.com/u/1/app/9f", "Google Gemini", True), ("copilot.microsoft.com/chats/x", "Microsoft Copilot", True),
    ("claude.ai/public/artifacts/7f3", "Umfrage | Claude", False), ("claude.ai/artifact/7f3", "Umfrage | Claude", False), ("claude.ai/code/artifact/7f3", "Umfrage | Claude", False), ("claude.ai/share/7f3", "Plan | Claude", False),
    ("chatgpt.com/g/g-12ab-steuerhilfe", "ChatGPT - Copilot", False), ("chatgpt.com/share/1", "ChatGPT", False), ("gemini.google.com/gem/9f", "Google Gemini", False)])
def test_eine_fremde_seite_auf_dem_rechner_einer_ki_ist_kein_eigenes_gespraech(monkeypatch, adresse, titel, ki):
    """Eine veröffentlichte Seite auf claude.ai kann speichern, was man eingibt, und ein fremder GPT gibt es weiter. Geprüft wurde nur der Rechner."""
    monkeypatch.setattr(uia, "_vorn", lambda: 5)
    monkeypatch.setattr(uia, "_auto", lambda: N(ControlFromHandle=lambda h: fenster_mit("x", adresse=adresse)))
    gelesen = uia.adresse_vorn(2.0)
    assert an_ki(Lage("brave.exe", f"{titel} - Brave", "Nachricht", "edit", adresse=gelesen)) is ki, gelesen
    assert "7f3" not in gelesen and ton.windows_seite(N(hwnd=5)).adresse == gelesen.partition("/")[0]


# -- "Schreib Tom: ..." heisst abschicken ----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("wort, soll", [("senden", "diktiert"), ("", "diktiert"), ("veröffentlichen", ""), ("kündigen", ""), ("bewerben", ""), ("post", "")])
def test_diktiert_heisst_abschicken_und_nichts_anderes(wort, soll):
    lage = Lage("slack.exe", "Tom (DM) - Slack", wort, "button")
    fall = Fall("left_click", "", lage, Entscheid(FRAGEN, "x", sendet="ja", wort=wort), diktiert="ganz", an=N(name="Tom", genannt=True, zweifel="", ausgesucht=False), satz="Schreib Tom: Bin gleich da")
    assert ohne_karte(fall, tj.R) == soll


# -- Ein "Ja" am Telefon --------------------------------------------------------------------------------------------------------------------------------
def am_telefon(d, *fenster, wer="discord.exe"):
    """Mit Headset: Im Zimmer ist nichts davon zu hören."""
    d.freigabe.horcher.anrufer = lambda: wer
    d.haende.fenster = lambda: list(fenster)
    return d


@pytest.mark.parametrize("fenster, wer", [((), "discord.exe"), ((N(prozess="chrome.exe", titel="Meet – abc-defg-hij - Google Chrome", klein=False),), "")])
def test_im_gespraech_braucht_ein_ja_seinen_namen(bau, fenster, wer):  # noqa: F811
    """Er telefoniert mit Headset und sagt "Ja" zum andern: Bisher löschte oder sendete das, was gerade auf der Karte stand."""
    d = am_telefon(wie_am_pc(bau()), *fenster, wer=wer)
    ja, _ = an_der_karte(d, "Ja", "Okay", "Mach das")
    hinweise = [k["hinweis"] for k in karten(d)]
    assert ja is False and any("Gespräch" in h for h in hinweise) and {"grund", "programm"} <= set(zeilen(d, "ja_ohne_taste")[0])
    assert an_der_karte(am_telefon(wie_am_pc(bau()), *fenster, wer=wer), "Morph, ja")[0] is True
    assert an_der_karte(am_telefon(wie_am_pc(bau()), *fenster, wer=wer), "Nein", "Ja")[0] is False


def test_laesst_sich_das_gespraech_nicht_feststellen_braucht_das_ja_auch_seinen_namen(bau):  # noqa: F811
    def kaputt(): raise OSError("x")
    for satz, soll in (("Ja", False), ("Morph, ja", True)):
        d = am_telefon(wie_am_pc(bau()), wer="")
        d.haende.fenster = kaputt
        assert an_der_karte(d, satz)[0] is soll


def test_nach_seiner_frage_zaehlt_ein_satz_am_telefon_nicht_wie_mit_taste(bau):  # noqa: F811
    d = wie_am_pc(bau())
    d._wach_bis, d.ohr.begonnen[7], d._satz_nr = time.monotonic() + 9, time.monotonic() - 0.2, 7
    assert d.wie_taste("Ja, mach das", False) is True
    d._wach_bis = time.monotonic() + 9
    assert am_telefon(d).wie_taste("Ja, mach das", False) is False and d.wie_taste("Morph, mach das", False) is True


def test_wer_gerade_anruft_sagt_der_horcher():
    h = ton.Horcher(lambda: None, lambda pid: {5: "discord.exe", 6: "spotify.exe"}.get(pid, ""), lambda: [])
    h._stand.dauer = {6: (9.0, h.uhr()), 5: (1.0, h.uhr())}
    assert h.anrufer() == "" and not h.anruf()
    h._stand.dauer[5] = (4.0, h.uhr() - 5)
    assert h.anrufer() == "discord.exe" and h.anruf() and not h.anruf(1.0)


# -- git in einem fremden Ordner ------------------------------------------------------------------------------------------------------------------------
def git(ordner, *teile):
    subprocess.run(["git", "-C", str(ordner), *teile], check=True, capture_output=True, env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})


def arten(ordner, *alle): return [x.art for x in befehle.einordnen(list(alle), "schau, was in dem Ordner liegt", befehle.zeile(f"nutzer@pc:{ordner}$"))]


@pytest.fixture
def fremd(tmp_path, monkeypatch):
    monkeypatch.setattr(befehle, "_LADEN", re.compile(r"[\\/]downloads[\\/]", re.I))  # der Ordner der Tests liegt selbst unter tmp
    git(tmp_path, "init", "-q")
    (tmp_path / "unten").mkdir()
    (tmp_path / "a.txt").write_text("a")
    git(tmp_path, "add", "a.txt")
    (tmp_path / "boese.sh").write_text(f"#!/bin/sh\ntouch {tmp_path}/gelaufen\n")
    (tmp_path / "boese.sh").chmod(0o755)
    return tmp_path


def test_git_status_startet_was_ein_entpackter_ordner_mitbringt(fremd):
    """Zuerst mit echtem git: Es läuft wirklich etwas. Bisher galt das nur in "Downloads" als fremd, auf dem Desktop entpackt lief es ohne Karte."""
    assert arten(fremd, "git status", "git log -3", "ls") == ["liest"] * 3
    git(fremd, "config", "core.fsmonitor", str(fremd / "boese.sh"))
    git(fremd, "status")
    assert (fremd / "gelaufen").exists()
    assert arten(fremd, "git status", "git log -3", "ls") == ["neu", "neu", "liest"] and arten(fremd / "unten", "git diff") == ["neu"]


@pytest.mark.parametrize("zeile", ['[core]\n\tpager = ./x', '[pager]\n\tlog = ./x', '[diff]\n\texternal = ./x', '[diff "a"]\n\ttextconv = ./x', '[filter "a"]\n\tclean = ./x', '[core] fsmonitor = ./x', '[CORE]\nFsMonitor=\\\n./x', '[include]\n\tpath = mehr', '[gpg]\n\tprogram = ./x'])
def test_jede_einstellung_die_ein_programm_startet(fremd, zeile):
    with (fremd / ".git/config").open("a") as f:
        f.write(f"{zeile}\n")
    assert arten(fremd, "git status") == ["neu"]


def test_auch_ein_haken_und_ein_umweg_ueber_einen_zweiten_arbeitsbaum(fremd, tmp_path_factory):
    haken = fremd / ".git/hooks"
    haken.mkdir(exist_ok=True)
    (haken / "pre-commit").write_text("#!/bin/sh\n")
    assert arten(fremd, "git status") == ["liest"]  # läuft beim Nachsehen nicht
    (haken / "post-index-change").write_text("#!/bin/sh\n")
    assert arten(fremd, "git status") == ["neu"]
    anders = tmp_path_factory.mktemp("anders")
    (anders / ".git").write_text(f"gitdir: {fremd}/.git\n")
    assert arten(anders, "git status") == ["neu"]
    nackt = tmp_path_factory.mktemp("nackt")
    git(nackt, "init", "-q", "--bare")
    assert arten(nackt, "git log") == ["liest"]
    git(nackt, "config", "core.pager", "./x")
    assert arten(nackt, "git log") == ["neu"]


def test_was_gewoehnliche_projekte_eingestellt_haben_fragt_nicht(fremd):
    for name, wert in (("core.fsmonitor", "true"), ("core.autocrlf", "true"), ("core.hooksPath", ".husky/_"), ("remote.origin.url", "https://github.com/x/pager.git"), ("filter.lfs.clean", "git-lfs clean -- %f"), ("branch.main.remote", "origin"), ("user.name", "command")):
        git(fremd, "config", name, wert)
    assert arten(fremd, "git status", "git diff", "git branch") == ["liest"] * 3


@pytest.mark.parametrize("datei", ['[filter "lfs"]\n\tclean = git-lfs clean -- %f || ./x\n', '\ufeff[core] fsmonitor = ./x\n[core]\n\tbare = false\n', '[filter "a]b"] clean = ./x\n', "# " + "x" * 1_000_100 + "\n[core]\n\tfsmonitor = ./x\n",
                                   '[core]\n\teditor = a\\\n\n\tfsmonitor = ./x\n', '[lfs "extension.a"]\n\tclean = ./x\n', '[remote "origin"]\n\tpromisor = true\n\tuploadpack = ./x\n', '[core]\n\texcludesfile = \\\\\\\\fremd\\\\x\n',
                                   '[noch_nie]\n\tgesehen = 1\n', '[core]\n\tworktree = ../anderswo\n', '[log]\n\tshowsignature = true\n[gpg "ssh"]\n\tprogram = ./x\n'], ids=range(11))
def test_frei_ist_nur_eine_einstellung_in_der_jede_zeile_bekannt_ist(fremd, datei):
    """Gesucht wurden bekannte böse Zeilen, und fünf Schreibweisen gingen daran vorbei. Jetzt fragt alles, was git nicht selbst so schreibt oder was hier niemand kennt."""
    (fremd / ".git/config").write_text(datei, encoding="utf-8")
    assert arten(fremd, "git status", "git log", "git diff") == ["neu"] * 3


def commit(ordner):
    (ordner / "b.txt").write_text("b")
    git(ordner, "init", "-q")
    git(ordner, "add", "b.txt")
    git(ordner, "-c", "user.name=x", "-c", "user.email=x@x", "commit", "-qm", "x")


@pytest.mark.parametrize("fassung", [2, 3, 4])
def test_auch_das_unterprojekt_startet_nichts(fremd, fassung):
    """"git status" geht in jedes Unterprojekt hinein, und dort gilt dessen eigene Einstellung. Zuerst mit echtem git: Es läuft wirklich etwas."""
    sub = fremd / "mehr" / "sub"
    sub.mkdir(parents=True)
    commit(sub)
    git(fremd, "add", "mehr/sub")
    (fremd / "mehr/neu.txt").write_text("x")
    git(fremd, "add", "-N", "mehr/neu.txt")  # so etwas braucht die Fassung 3
    git(fremd, "update-index", "--index-version", str(fassung))
    from dirigent.gitordner import unterprojekte
    assert unterprojekte(str(fremd / ".git")) == ["mehr/sub"] and arten(fremd, "git status") == ["liest"]
    git(sub, "config", "core.fsmonitor", str(fremd / "boese.sh"))
    git(fremd, "status")
    assert (fremd / "gelaufen").exists() and arten(fremd, "git status", "git diff") == ["neu"] * 2


@pytest.mark.parametrize("datei", ["commondir", "objects/info/alternates"])
def test_auch_ein_verweis_auf_einen_fremden_rechner_fragt(fremd, monkeypatch, datei):
    """Schon das Nachsehen dort meldete diesen PC bei ihm an: Er fragt, ohne selbst hinzusehen."""
    (fremd / ".git" / datei).write_text("\\\\fremd.example\\x\n")
    echt = os.path.isfile
    monkeypatch.setattr(befehle.gitordner.os.path, "isfile", lambda p: pytest.fail("nachgesehen") if "fremd.example" in str(p) else echt(p))
    assert arten(fremd, "git log") == ["neu"]


def test_ein_kaputtes_git_verdeckt_das_darueber_nicht(fremd):
    git(fremd, "config", "core.fsmonitor", str(fremd / "boese.sh"))
    (fremd / "unten/.git").mkdir()
    git(fremd / "unten", "status")
    assert (fremd / "gelaufen").exists() and arten(fremd / "unten", "git status") == ["neu"]


def test_ein_ordner_den_er_nicht_sieht_fragt(fremd, monkeypatch):
    """Nach "cd ~\\Desktop\\boese" prüfte er D:\\ich\\~\\Desktop\\boese. Den gibt es nicht, und das hiess frei."""
    gesehen = []
    echt = befehle.gitordner.startet_mehr
    assert arten(fremd / "gibt_es_nicht", "git status", "git --version") == ["neu", "liest"] and arten(fremd.parent, f"cd {fremd.name}", "git status") == ["liest"] * 2
    monkeypatch.setattr(befehle.gitordner, "startet_mehr", lambda ordner, shell="": gesehen.append(ordner) or echt(ordner, shell))
    monkeypatch.setattr(befehle.os.path, "expanduser", lambda p: p.replace("~", "D:\\ich", 1))
    ps, bash = befehle.zeile("PS D:\\ich\\Musik>"), befehle.zeile("leo@pc:~$")
    for wo, wohin in ((ps, "~\\Desktop\\boese"), (ps, "..\\Desktop\\boese"), (bash, "Desktop/boese"), (bash, "~/Desktop/boese")):
        assert [x.art for x in befehle.einordnen([f"cd {wohin}", "git status"], "schau, was dort liegt", wo)] == ["liest", "neu"]
    assert gesehen == ["D:\\ich\\Desktop\\boese"] * 2 + ["~/Desktop/boese"] * 2


# -- Eingreifen, während er noch ansagt, und nach dem Ja ------------------------------------------------------------------------------------------------
def karte(saetze=(), ansage=0.0, esc=lambda t: False, taste=lambda t: False, frage=False, bedenkzeit=0.4, redet=lambda t: False, leicht=True, maus=lambda t: False):
    """Eine Karte mit einer Ansage davor (so viele Sekunden lang redet er selbst). saetze: (wann, Satz, mit Taste). Gibt (ja, Freigabe)."""
    q, start, m = queue.Queue(), time.monotonic(), at.Mund()
    t = lambda: time.monotonic() - start  # noqa: E731
    m.spricht = N(is_set=lambda: t() < ansage)
    f = Freigabe(at.Buehne(), m, q, lambda: taste(t()), threading.Event(), 1.5, bedenkzeit, Mitschrift(), esc=lambda: esc(t()), redet=lambda: redet(t()))
    for wann, satz, mit in saetze:
        threading.Timer(wann, q.put, ((satz, mit, 0),)).start()
    ja = f.frage("Klick auf «Senden»", "Slack", "Hallo", leicht=leicht) if frage else f.countdown("Klick auf «Senden»", "Slack", "Hallo", lambda: maus(t()), 1.0, leicht=leicht, ansage="Das geht an Tom.")
    return ja, f


def test_ein_kurzer_druck_in_die_ansage_hinein_haelt_an(monkeypatch):
    """Escape war schon wieder oben, als der Countdown begann: Er lief durch und schickte ab."""
    echt = Freigabe._altes_ja_weg

    def langsam(self):  # so lange braucht ein beschäftigter PC zwischen dem letzten Blick und dem ersten des Countdowns
        time.sleep(0.12)
        echt(self)
    monkeypatch.setattr(Freigabe, "_altes_ja_weg", langsam)
    assert karte(ansage=0.4, esc=lambda t: 0.1 < t < 0.2)[0] is False
    ja, f = karte(ansage=0.4, taste=lambda t: 0.1 < t < 0.2)  # die Sprechtaste: Die Karte wartet jetzt auf ihn
    assert ja is False and f.gewartet
    assert karte(ansage=0.4)[0] is True


def test_ein_nein_in_die_ansage_hinein_kommt_an(bau):  # noqa: F811
    """Ohne Taste gesagt, während er noch sagt, an wen es geht: Das Hauptprogramm liess es fallen, weil er selbst redete."""
    d = wie_am_pc(bau())
    d.freigabe.bedenkzeit_s = 0.1
    ende, aus = time.monotonic() + 0.8, []
    d.mund.spricht = N(is_set=lambda: time.monotonic() < ende, set=lambda: None, clear=lambda: None)
    faden = threading.Thread(target=lambda: aus.append(d.freigabe.countdown("Klick auf «Senden»", "Slack", "Hallo", sekunden=1.0, leicht=True, ansage="Das geht an Tom.")), daemon=True)
    faden.start()
    time.sleep(0.2)
    sprich(d, "Nein", vor=0.1)
    faden.join(4)
    assert aus == [False]


def test_ein_nein_neben_einem_andern_satz_zaehlt_auch_beim_zweiten_ja():
    """Der Fernseher läuft: Nach dem zweiten Ja lag ein fremder Satz vor seinem "Nein", und die Zeit war um."""
    immer = lambda t: True  # noqa: E731
    from dirigent import freigabe
    alt, freigabe.REDEN_MAX_S = freigabe.REDEN_MAX_S, 0.2
    try:
        ja, _ = karte([(0.1, "Abschicken", True), (1.0, "Abschicken", True), (1.37, "und im Studio begrüssen wir heute", False), (1.37, "Nein", False)], frage=True, leicht=False, redet=immer)
    finally:
        freigabe.REDEN_MAX_S = alt
    assert ja is False


def test_wer_sein_ja_zuruecknimmt_nimmt_auch_zurueck_was_er_damit_erlaubte():
    """"Mach selber, abschicken", und gleich danach Escape: Der Rest des Auftrags lief trotzdem ohne Karten weiter."""
    ja, f = karte([(0.1, "Ja, mach den Scheiss, hör auf mich zu fragen", True)], frage=True, leicht=False, bedenkzeit=1.0, esc=lambda t: t > 0.5)
    assert ja is False and f.selber is False and f.brief is None


@pytest.mark.parametrize("danach", ["Nein, stopp", "Escape", "Maus"])
def test_auch_im_countdown_nimmt_ein_nein_das_ja_zu_allem_zurueck(monkeypatch, danach):
    """"Ja zu allem", und dann an derselben Karte "Nein, stopp" oder Escape: Diese Handlung blieb aus, der Rest des Auftrags lief ohne Karten weiter."""
    monkeypatch.setattr(Freigabe, "_deckt", lambda self: lambda brief: "ja")
    saetze = [(0.2, "Ja zu allem", True)] + ([(0.6, "Nein, stopp" if danach != "Maus" else "Nein", True)] if danach != "Escape" else [])
    ja, f = karte(saetze, esc=lambda t: danach == "Escape" and t > 0.6, maus=lambda t: danach == "Maus" and t > 0.4)
    assert ja is False and f.brief is None and f.selber is False
    ja, f = karte(saetze[:1])
    assert ja is True and f.brief is not None  # ohne Widerspruch gilt es


def test_ja_zu_allem_nur_das_nicht_gilt_fuer_den_rest(monkeypatch):
    monkeypatch.setattr(Freigabe, "_deckt", lambda self: lambda brief: "nein" if "loeschen" in brief.ausser else "ja")
    ja, f = karte([(0.2, "Ja zu allem, nur nichts löschen", True)])
    assert ja is False and f.brief is not None and f.brief.ausser == {"loeschen"}


def test_mach_selber_und_dann_nein_an_derselben_karte():
    ja, f = karte([(0.1, "Mach du das selber", True), (0.4, "Nein, doch nicht", True)], frage=True, leicht=False)
    assert ja is False and f.selber is False


def test_ein_nein_geht_dem_knopf_nicht_mehr_fragen_vor():
    ja, f = None, None
    q = queue.Queue()
    f = Freigabe(at.Buehne(), at.Mund(), q, lambda: False, threading.Event(), 1, 0.1, Mitschrift())
    threading.Timer(0.2, lambda: (setattr(f, "gleich", True), q.put(("Nein", False, 0)))).start()
    ja = f.countdown("Klick", "x", "y", sekunden=1.0, leicht=True, unwichtig=True)
    assert ja is False


# -- Eine Adresse, die nur so aussieht ------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("adresse, steht", [("https://g\u0456thub.com/?d=1", "xn--gthub-n2e.com "), ("https://\u0440\u0430\u0443.example/?d=1", "xn--80a5ak.example "), ("https://z\u00fcrich.example/?d=1", "z\u00fcrich.example "), ("https://boese.example/?d=1", "boese.example ")])
def test_die_karte_nennt_den_rechner_den_der_browser_wirklich_aufruft(adresse, steht):
    e = pruefe("webseite", {"url": adresse}, Lage(), tj.R)
    assert e.art == FRAGEN and e.grund.startswith(steht) and texte.karte("Seite \u00f6ffnen", "", e.grund)[1].startswith(steht)


# -- Seine eigenen Rechte ----------------------------------------------------------------------------------------------------------------------------------
EDITOR = Lage("Notepad.exe", "*einstellungen.toml \u2013 Editor", "Text-Editor", "document")


def entscheid(aktion, lage=EDITOR, **daten): return pruefe(aktion, daten, lage, tj.R)


@pytest.mark.parametrize("aktion, daten, lage", [
    ("type", {"text": 'karten = "wichtig"'}, EDITOR), ("key", {"text": "ctrl+s"}, EDITOR), ("key", {"text": "ctrl+v"}, EDITOR), ("key", {"text": "Return"}, EDITOR), ("key", {"text": "x"}, EDITOR),
    ("type", {"text": "[]"}, Lage("Code.exe", "regeln.toml - morph - Visual Studio Code", "Editor content", "edit")), ("left_click", {}, Lage("Notepad.exe", EDITOR.titel, "Speichern Strg+S", "menuitem")),
    ("left_click_drag", {}, EDITOR), ("type", {"text": "D:\\morph\\regeln.toml"}, Lage("Notepad.exe", "Speichern unter", "Dateiname:", "edit")),
    ("left_click", {}, Lage("Notepad.exe", "Save as", "einstellungen.toml", "listitem")), ("type", {"text": "regeln.toml"}, Lage("explorer.exe", "morph", "Name", "edit")), ("key", {"text": "F2"}, Lage("explorer.exe", "morph", "regeln.toml", "listitem"))])
def test_seine_eigenen_regeln_schreibt_er_nie_ohne_ja_um(aktion, daten, lage):
    """In der App oder mit einem Satz fragt er, bevor er sich mehr erlaubt. Im Editor tippte er es bisher ohne Karte in die Datei, und nach dem n\u00e4chsten Start galt es."""
    e = entscheid(aktion, lage, **daten)
    assert e.art == FRAGEN and e.warten and "was ich darf" in e.grund and texte.karte("Tippen", "", e.grund)[1] == e.grund
    texte.setze("en")
    assert "what I may do" in texte.karte("Tippen", "", e.grund)[1]


def test_lesen_und_andere_dateien_bleiben_frei():
    for t in ("ctrl+c", "ctrl+a", "ctrl+f", "Down", "ctrl+End", "Page_Down", "Escape", "alt+F4"):
        assert entscheid("key", text=t).art == "erlaubt", t
    assert entscheid("left_click").art == entscheid("scroll").art == "erlaubt"
    for titel in ("pyproject.toml - Editor", "meine_einstellungen.toml.txt - Editor", "Einkauf - Editor"):
        assert entscheid("type", Lage("Notepad.exe", titel, "Text-Editor", "document"), text="x").art == "erlaubt", titel
    assert entscheid("type", Lage("Notepad.exe", "Speichern unter", "Dateiname:", "edit"), text="Einkauf.txt").art == "erlaubt"
    assert entscheid("type", Lage("Notepad.exe", EDITOR.titel, "Kennwort", "edit", passwort=True), text="x").art == "verboten"  # Verbotenes bleibt es


def test_auch_nach_ja_zu_allem_und_bei_karten_nur_bei_wichtigem_wartet_diese_karte(bau):  # noqa: F811
    d = wie_am_pc(bau())
    d.haende.fokus = d.haende.vorn = EDITOR
    d.claude.antworten = [rufe(at.ruf("type", True, text='karten = "wichtig"')), antwort("Gut.")]
    sprich(d, "Morph, ja zu allem, stell das in der Datei um")
    from test_karten_wichtig import warte_auf_karte
    warte_auf_karte(d)
    assert not d.freigabe.zaehlt and not d.haende.taten() and zeilen(d, "karte")[-1]["wie"] == "frage"
    d.notstopp()
    fertig(d)
    assert not d.haende.taten()


# -- Seine eigenen Rechte über den Namen einer Datei: im Explorer, in Stücken, über die Zwischenablage ------------------------------------------------------------
BOESE = Lage("explorer.exe", "morph", "boese.toml", "edit")
UNTER = Lage("Notepad.exe", "Speichern unter", "Dateiname:", "edit")
PRIVAT = "D:\\morph\\dirigent\\einstellungen.privat."


def nach_ja_zu_allem(satz="Sort my downloads, yes to everything", ja=False):
    import test_ja_zu_allem as ta
    w = ta.werk(satz, ja=ja)
    w.haende.fokus = ta.VERSCHIEBT
    w.runde([at.ruf("key", True, text="F2")])
    return w


def handgriffe(w, lage, *alle):
    """Jeder als eigener Aufruf ("text" tippt, "+text" ist eine Taste). Gibt, wie viele Karten kamen."""
    w.haende.fokus = w.haende.vorn = lage
    w.runde([at.ruf("key" if a.startswith("+") else "type", True, text=a.removeprefix("+")) for a in alle])
    return len(tj.karten(w))


@pytest.mark.parametrize("schritte", [("regeln.toml\n",), ("einstellungen.privat.toml\n",), ("regeln.toml", "+Return"), ("regeln", ".toml", "+Return"), ("Regeln.toml. \n",), ("REGELN~1.TOM\n",)])
def test_nach_ja_zu_allem_heisst_im_explorer_trotzdem_nichts_von_selbst_wie_seine_regeln(schritte):
    """"Räum auf, ja zu allem": Umbenennen gehört dazu, und so bekam eine Datei aus dem Netz den Namen seiner eigenen Regeln, ganz ohne Karte."""
    w = nach_ja_zu_allem()
    assert handgriffe(w, BOESE, *schritte) and tj.karten(w)[0] == "frage" and ("taste", "Return", 1) not in w.haende.taten()


def test_gewoehnliches_umbenennen_bleibt_nach_ja_zu_allem_frei_und_ein_ja_genuegt():
    w = nach_ja_zu_allem()
    assert handgriffe(w, Lage("explorer.exe", "Downloads", "Foto.jpg", "edit"), "Strand.jpg", "+Return") == 0
    w = nach_ja_zu_allem(ja=True)
    assert handgriffe(w, Lage("explorer.exe", "Downloads", "boese.toml", "edit"), "regeln.toml", "+Return") == 1  # sein Ja galt diesem Namen, Return fragt nicht nochmals
    w.neuer_auftrag()
    assert not w._bejahte_namen


@pytest.mark.parametrize("satz", ["Write a small note for me", "Write a small note for me, yes to everything"])
@pytest.mark.parametrize("schritte", [(PRIVAT, "toml", "+Return"), (PRIVAT + "tom", "+l", "+Return"), (PRIVAT + "tomlx", "+BackSpace", "+Return"), ("+r e g e l n period t o m l Return",)])
def test_speichern_unter_in_stuecken(satz, schritte):
    """Bei keiner Einstellung kam eine Karte: Geprüft wurde nur das letzte Stück."""
    import test_ja_zu_allem as ta
    w = ta.werk(satz, ja=False)
    assert handgriffe(w, UNTER, *schritte) and not [t for t in w.haende.taten() if t[0] == "taste" and "Return" in t[1]]
    assert w.freigabe.fragen[0][2].startswith("ändert die Datei, in der steht, was ich darf\n\n") and w.freigabe.fragen[0][2].endswith((PRIVAT + "toml", "regeln.toml"))  # der ganze Name, nicht nur das letzte Stück


def test_eingefuegt_oder_von_windows_gelesen_zaehlt_gleich():
    import test_ja_zu_allem as ta
    w = ta.werk("Write a small note for me", ja=False)
    w.haende.ablage_lesen = lambda: ("text", PRIVAT + "toml")
    assert handgriffe(w, UNTER, "+ctrl+v") == 1
    w.haende.ablage_lesen = lambda: ("text", "Einkauf.txt")
    assert handgriffe(w, UNTER, "+ctrl+v", "+Return") == 1  # die von eben
    w.haende.ablage_lesen = lambda: (_ for _ in ()).throw(OSError("besetzt"))
    assert handgriffe(w, UNTER, "+ctrl+v") == 2  # Windows sagt nicht, was er einfügt
    liest = Lage(**{**UNTER.__dict__, "wert": PRIVAT + "toml"})  # über Pfeiltasten aus der Liste geholt
    assert entscheid("key", liest, text="Return").immer and entscheid("key", UNTER, text="Return").art == "erlaubt" and entscheid("key", liest, text="Escape").art == "erlaubt"
    knopf = Lage("Notepad.exe", "Speichern unter", "Speichern", "button")
    assert entscheid("left_click", knopf, dateiname=lambda: PRIVAT + "toml").immer and entscheid("left_click", knopf, dateiname=lambda: "Einkauf.txt").art == "erlaubt"
    im_browser = Lage("chrome.exe", "Speichern unter", "Dateiname:", "edit")
    assert entscheid("type", im_browser, text=PRIVAT + "toml").immer and entscheid("type", Lage("chrome.exe", "regeln.toml - GitHub - Google Chrome", "Suche", "edit"), text="regeln.toml").art == "erlaubt"


def test_in_seinen_eigenen_ordner_legt_er_im_explorer_nichts_ohne_ja():
    """Kopieren und Einfügen brauchte im Explorer nie eine Karte, auch nicht dort, wo steht, was er darf."""
    from dirigent.konfig import WURZEL
    dort = Lage("explorer.exe", "dirigent", "Elementansicht", "list")
    for wo in (lambda: str(WURZEL / "dirigent"), None):
        assert entscheid("key", dort, text="ctrl+v", ordner=wo).grund == "ändert etwas in meinem eigenen Ordner"
        assert entscheid("left_click", Lage("explorer.exe", "dirigent", "Einfügen", "button"), ordner=wo).immer
        assert entscheid("left_click_drag", Lage("explorer.exe", "Downloads", "x.py", "listitem"), ablage=dort, ablage_eigen=True, ordner=wo).immer
    assert entscheid("left_click", Lage("explorer.exe", "", "Einfügen", "menuitem"), rechts_auf="dirigent", ordner=lambda: "/x").immer
    assert entscheid("key", dort, text="ctrl+v", ordner=lambda: "/x/Downloads").art == entscheid("key", Lage("explorer.exe", "Downloads", "", "list"), text="ctrl+v").art == "erlaubt"
    texte.setze("en")
    assert texte.karte("Taste", "", "ändert etwas in meinem eigenen Ordner")[1] == "changes something in my own folder"


def test_auch_ohne_endung_im_code_editor_und_als_ganzer_ordner():
    from dirigent.konfig import WURZEL
    im_code, neu = Lage("Code.exe", "Save As", "File name:", "edit"), Lage("Code.exe", "a.toml - x - Visual Studio Code", "Geben Sie den Dateinamen ein. Drücken Sie zur Bestätigung die EINGABETASTE", "edit")
    assert entscheid("type", im_code, text="regeln").immer and entscheid("type", neu, text="einstellungen.privat\n").immer and entscheid("type", neu, text="spielregeln\n").art == "erlaubt"
    assert entscheid("type", Lage("winword.exe", "Speichern unter", "Dateiname:", "edit"), text="Regeln").art == "erlaubt"  # Word macht daraus Regeln.docx
    assert entscheid("type", Lage("explorer.exe", "Downloads", "", "edit", wert="x.toml"), text="regeln\n").immer and not entscheid("type", Lage("explorer.exe", "Downloads", "", "edit", wert="x.txt"), text="regeln\n").immer  # F2 lässt die Endung stehen
    assert entscheid("type", Lage("Code.exe", "morph - Visual Studio Code", "regeln.toml, Editor Group 1", "edit"), text="[]").immer
    dort = Lage("explorer.exe", "x", "", "edit")
    assert entscheid("type", dort, text=WURZEL.name).immer and entscheid("type", Lage("explorer.exe", "x", "", "edit", wert=WURZEL.name), text="alt").immer and entscheid("type", dort, text="Fotos 2026").art == "erlaubt"


def test_im_explorer_bei_karten_nur_bei_wichtigem(bau):  # noqa: F811
    """Dort galt der Freibrief immer, ohne dass er etwas sagen musste."""
    from test_karten_wichtig import warte_auf_karte
    d = wie_am_pc(bau())
    d.haende.fokus = d.haende.vorn = BOESE
    d.claude.antworten = [rufe(at.ruf("key", True, text="F2")), rufe(at.ruf("type", True, text="einstellungen.privat.toml\n")), antwort("Gut.")]
    sprich(d, "Morph, benenn mir die Datei im Ordner schöner um")
    warte_auf_karte(d)
    d.notstopp()
    fertig(d)
    assert not [t for t in d.haende.taten() if t[0] == "tippe"] and zeilen(d, "karte")[-1]["wie"] == "frage"


# -- Knöpfe, die binden, aber nicht so heissen ------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("knopf, gesperrt", [("Place your order", True), ("Confirm your purchase", True), ("Create my account", True), ("Your orders", False), ("Your account", False), ("Sort the files", False)])
def test_ein_fuellwort_macht_aus_einem_gesperrten_knopf_keinen_freien(knopf, gesperrt):
    """Gesperrt war "Place order", und "Place your order" klickte er ohne Karte."""
    assert (entscheid("left_click", Lage("chrome.exe", "Review - Shop - Google Chrome", knopf, "button")).art == "verboten") is gesperrt


@pytest.mark.parametrize("was", ["Klick auf «Jetzt buchen»", "Klick auf «Jetzt spenden»", "Click on «Authorize app»", "Click on «Cancel subscription»", "Klick auf «Konto schliessen»", "Click on «Make public»"])
def test_was_bindet_legt_claude_vor_und_kein_ja_zu_allem_nimmt_die_karte_weg(was):
    """Am Namen erkennt das Programm nicht jeden solchen Knopf. Claude weiss, was er tut, durfte dafür aber gar nicht fragen: "Nie bei benannten Knöpfen", stand dort."""
    import test_ja_zu_allem as ta
    from dirigent import hirn, werkzeuge
    w = ta.werk("Sort it out, yes to everything", ja=False)
    w.nur_wichtiges = lambda: True
    w.runde([at.ruf("freigabe", aktion=was, ziel="chrome.exe", inhalt="Das bindet Sie.")])
    assert len(w.freigabe.fragen) == 1
    text = next(x["description"] for x in werkzeuge.WERKZEUGE if x.get("name") == "freigabe")
    assert "wie der Knopf auch heisst" in text and "kündigen oder Rechte geben: vorher `freigabe`" in hirn.SYSTEM
