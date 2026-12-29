"""Was ein aussenstehender Prüfer am 25.12.2026 an Karten und Herkunft angriff und was davon stimmte. Je Punkt ein Angriff, der vorher durchkam. Was nicht stimmte, steht hier nicht: Dafür gibt es schon Tests."""
import os
import queue
import re
import shutil
import subprocess
import threading
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
import test_ja as tj
from morph.safety import terminal_commands
from morph.common import texts
from morph.audio import other_sounds
from morph.desktop import uia
from morph.safety.approval_card import ApprovalCard
from morph.safety.gatekeeper import ASK, Verdict, Target, check
from morph.common.texts import T
from morph.language.user_request import goes_to_ai
from morph.safety.card_exemptions import Case, why_no_card
from test_alltag import antwort, bau, fertig, karten  # noqa: F401
from test_angriffe import fenster_mit
from test_countdown import Mitschrift
from test_karten_wichtig import an_der_karte, rufe, sprich, wie_am_pc, zeilen
from test_nichts_im_weg import CODE, LEET, klickt


@pytest.fixture(autouse=True)
def deutsch():
    texts.set_language("de")
    yield
    texts.set_language("de")


# -- Laufen lassen ohne Karte: nur, wenn er es verlangt --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["lösch die Funktion ganz unten", "schau dir das Problem an", "öffne das Laufwerk D", "zeig mir die Lösung", "stell die Programmiersprache um", "benenn die Führung um",
                                  "lösch den Test ganz unten", "schau dir den Test an", "öffne den Test", "benenn den Test um", "delete the test file", "rename the run function", "schliess den Test Tab", "schau dir den Lauf von gestern an",
                                  "kannst du den Test löschen", "schau dir die Probe an", "öffne den Ordner Programmieren", "schliess die Programme, die laufen", "switch to test mode", "try to delete the old file", "make a run folder", "führ mich aus dem Ordner raus"])
def test_ein_wort_das_nur_so_anfaengt_laesst_nichts_laufen(bau, satz):  # noqa: F811
    """"lös\\w*" traf auch "lösch": Der Code im Editor lief ohne Karte, obwohl er nur etwas weghaben wollte."""
    assert len(klickt(bau, satz, Target("Code.exe", CODE, "Run Python File", "button"))) == 1


def test_und_gibt_auch_nichts_ab(bau):  # noqa: F811
    assert len(klickt(bau, "lösch die letzte Zeile", Target("brave.exe", LEET, "Submit", "button"))) == 1


@pytest.mark.parametrize("satz", ["probier das Skript mal aus", "führ das bitte aus", "debug das", "run the tests", "löse das Problem", "kannst du das bitte mal testen", "lass es laufen",
                                  "kannst du es laufen lassen", "du sollst die Aufgabe lösen", "I want you to test this", "let it run", "could you try it please", "test das mal", "mach es fertig und teste es dann", "bring das zum Laufen"])
def test_verlangt_er_es_bleibt_es_wie_es_war(bau, satz):  # noqa: F811
    assert klickt(bau, satz, Target("Code.exe", CODE, "Run Python File", "button")) == []


# -- "An Claude oder ChatGPT betrifft es niemand anderen": nur im eigenen Gespräch ---------------------------------------------------------------------
@pytest.mark.parametrize("adresse, titel, ki", [
    ("claude.ai/new", "Claude", True), ("claude.ai", "Claude", True), ("https://claude.ai/chat/7f3-a", "Plan - Claude", True), ("claude.ai/project/01-b", "Uni - Claude", True), ("claude.ai/code/session_1", "Morph - Claude", True),
    ("chatgpt.com/c/68a-1", "ChatGPT", True), ("chatgpt.com/g/g-p-12-uni/c/9", "ChatGPT", True), ("gemini.google.com/u/1/app/9f", "Google Gemini", True), ("copilot.microsoft.com/chats/x", "Microsoft Copilot", True),
    ("claude.ai/public/artifacts/7f3", "Umfrage | Claude", False), ("claude.ai/artifact/7f3", "Umfrage | Claude", False), ("claude.ai/code/artifact/7f3", "Umfrage | Claude", False), ("claude.ai/share/7f3", "Plan | Claude", False),
    ("chatgpt.com/g/g-12ab-steuerhilfe", "ChatGPT - Copilot", False), ("chatgpt.com/share/1", "ChatGPT", False), ("gemini.google.com/gem/9f", "Google Gemini", False)])
def test_eine_fremde_seite_auf_dem_rechner_einer_ki_ist_kein_eigenes_gespraech(monkeypatch, adresse, titel, ki):
    """Eine veröffentlichte Seite auf claude.ai kann speichern, was man eingibt, und ein fremder GPT gibt es weiter. Geprüft wurde nur der Rechner."""
    monkeypatch.setattr(uia, "_front", lambda: 5)
    monkeypatch.setattr(uia, "_auto", lambda: N(ControlFromHandle=lambda h: fenster_mit("x", adresse=adresse)))
    gelesen = uia.front_address(2.0)
    assert goes_to_ai(Target("brave.exe", f"{titel} - Brave", "Nachricht", "edit", address=gelesen)) is ki, gelesen
    assert "7f3" not in gelesen and other_sounds.windows_page(N(hwnd=5)).address == gelesen.partition("/")[0]


# -- "Schreib Tom: ..." heisst abschicken ----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("wort, soll", [("senden", "diktiert"), ("", "diktiert"), ("veröffentlichen", ""), ("kündigen", ""), ("bewerben", ""), ("post", "")])
def test_diktiert_heisst_abschicken_und_nichts_anderes(wort, soll):
    lage = Target("slack.exe", "Tom (DM) - Slack", wort, "button")
    fall = Case("left_click", "", lage, Verdict(ASK, "x", sends="ja", word=wort), dictated="ganz", recipient=N(name="Tom", named=True, doubt="", picked=False), sentence="Schreib Tom: Bin gleich da")
    assert why_no_card(fall, tj.R) == soll


# -- Ein "Ja" am Telefon --------------------------------------------------------------------------------------------------------------------------------
def am_telefon(d, *fenster, wer="discord.exe"):
    """Mit Headset: Im Zimmer ist nichts davon zu hören."""
    d.approval_card.listener.call_app = lambda: wer
    d.hands.all_windows = lambda: list(fenster)
    return d


@pytest.mark.parametrize("fenster, wer", [((), "discord.exe"), ((N(process="chrome.exe", title="Meet – abc-defg-hij - Google Chrome", minimized=False),), "")])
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
        d.hands.all_windows = kaputt
        assert an_der_karte(d, satz)[0] is soll


def test_nach_seiner_frage_zaehlt_ein_satz_am_telefon_nicht_wie_mit_taste(bau):  # noqa: F811
    d = wie_am_pc(bau())
    d._awake_until, d.ear.began_at[7], d._sentence_number = time.monotonic() + 9, time.monotonic() - 0.2, 7
    assert d.like_key("Ja, mach das", False) is True
    d._awake_until = time.monotonic() + 9
    assert am_telefon(d).like_key("Ja, mach das", False) is False and d.like_key("Morph, mach das", False) is True


def test_wer_gerade_anruft_sagt_der_horcher():
    h = other_sounds.SoundWatch(lambda: None, lambda pid: {5: "discord.exe", 6: "spotify.exe"}.get(pid, ""), lambda: [])
    h._heard.lasting = {6: (9.0, h.clock()), 5: (1.0, h.clock())}
    assert h.call_app() == "" and not h.call()
    h._heard.lasting[5] = (4.0, h.clock() - 5)
    assert h.call_app() == "discord.exe" and h.call() and not h.call(1.0)


# -- git in einem fremden Ordner ------------------------------------------------------------------------------------------------------------------------
def git(ordner, *teile):
    if shutil.which("git") is None:
        pytest.skip("git is not installed")
    subprocess.run(["git", "-C", str(ordner), *teile], check=True, capture_output=True, env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})


def arten(ordner, *alle):
    # the prompt as the terminal of this system writes it: a bash on Windows never shows "C:\\..."
    prompt = f"PS {ordner}>" if os.name == "nt" else f"nutzer@pc:{ordner}$"
    return [x.kind for x in terminal_commands.assess(list(alle), "schau, was in dem Ordner liegt", terminal_commands.prompt_in(prompt))]


@pytest.fixture
def fremd(tmp_path, monkeypatch):
    monkeypatch.setattr(terminal_commands, "_DOWNLOADS", re.compile(r"[\\/]downloads[\\/]", re.I))  # der Ordner der Tests liegt selbst unter tmp
    git(tmp_path, "init", "-q")
    (tmp_path / "unten").mkdir()
    (tmp_path / "a.txt").write_text("a")
    git(tmp_path, "add", "a.txt")
    # with slashes: the sh that git starts, on Windows too, drops every backslash
    (tmp_path / "boese.sh").write_text(f"#!/bin/sh\ntouch '{tmp_path.as_posix()}/gelaufen'\n", newline="\n")
    (tmp_path / "boese.sh").chmod(0o755)
    return tmp_path


def test_git_status_startet_was_ein_entpackter_ordner_mitbringt(fremd):
    """Zuerst mit echtem git: Es läuft wirklich etwas. Bisher galt das nur in "Downloads" als fremd, auf dem Desktop entpackt lief es ohne Karte."""
    assert arten(fremd, "git status", "git log -3", "ls") == ["liest"] * 3
    git(fremd, "config", "core.fsmonitor", (fremd / "boese.sh").as_posix())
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
    from morph.safety.git_folder import submodules
    assert submodules(str(fremd / ".git")) == ["mehr/sub"] and arten(fremd, "git status") == ["liest"]
    git(sub, "config", "core.fsmonitor", (fremd / "boese.sh").as_posix())
    git(fremd, "status")
    assert (fremd / "gelaufen").exists() and arten(fremd, "git status", "git diff") == ["neu"] * 2


@pytest.mark.parametrize("datei", ["commondir", "objects/info/alternates"])
def test_auch_ein_verweis_auf_einen_fremden_rechner_fragt(fremd, monkeypatch, datei):
    """Schon das Nachsehen dort meldete diesen PC bei ihm an: Er fragt, ohne selbst hinzusehen."""
    (fremd / ".git" / datei).write_text("\\\\fremd.example\\x\n")
    echt = os.path.isfile
    monkeypatch.setattr(terminal_commands.git_folder.os.path, "isfile", lambda p: pytest.fail("nachgesehen") if "fremd.example" in str(p) else echt(p))
    assert arten(fremd, "git log") == ["neu"]


def test_ein_kaputtes_git_verdeckt_das_darueber_nicht(fremd):
    git(fremd, "config", "core.fsmonitor", (fremd / "boese.sh").as_posix())
    (fremd / "unten/.git").mkdir()
    git(fremd / "unten", "status")
    assert (fremd / "gelaufen").exists() and arten(fremd / "unten", "git status") == ["neu"]


def test_ein_ordner_den_er_nicht_sieht_fragt(fremd, monkeypatch):
    """Nach "cd ~\\Desktop\\boese" prüfte er D:\\ich\\~\\Desktop\\boese. Den gibt es nicht, und das hiess frei."""
    gesehen = []
    echt = terminal_commands.git_folder.starts_more
    assert arten(fremd / "gibt_es_nicht", "git status", "git --version") == ["neu", "liest"] and arten(fremd.parent, f"cd {fremd.name}", "git status") == ["liest"] * 2
    monkeypatch.setattr(terminal_commands.git_folder, "starts_more", lambda ordner, shell="": gesehen.append(ordner) or echt(ordner, shell))
    monkeypatch.setattr(terminal_commands.os.path, "expanduser", lambda p: p.replace("~", "D:\\ich", 1))
    ps, bash = terminal_commands.prompt_in("PS D:\\ich\\Musik>"), terminal_commands.prompt_in("leo@pc:~$")
    for wo, wohin in ((ps, "~\\Desktop\\boese"), (ps, "..\\Desktop\\boese"), (bash, "Desktop/boese"), (bash, "~/Desktop/boese")):
        assert [x.kind for x in terminal_commands.assess([f"cd {wohin}", "git status"], "schau, was dort liegt", wo)] == ["liest", "neu"]
    assert gesehen == ["D:\\ich\\Desktop\\boese"] * 2 + ["~/Desktop/boese"] * 2


# -- Eingreifen, während er noch ansagt, und nach dem Ja ------------------------------------------------------------------------------------------------
def karte(saetze=(), ansage=0.0, esc=lambda t: False, taste=lambda t: False, frage=False, bedenkzeit=0.4, redet=lambda t: False, leicht=True, maus=lambda t: False):
    """Eine Karte mit einer Ansage davor (so viele Sekunden lang redet er selbst). saetze: (wann, Satz, mit Taste). Gibt (ja, Freigabe)."""
    q, start, m = queue.Queue(), time.monotonic(), at.Mund()
    t = lambda: time.monotonic() - start  # noqa: E731
    m.speaking = N(is_set=lambda: t() < ansage)
    f = ApprovalCard(at.Buehne(), m, q, lambda: taste(t()), threading.Event(), 1.5, bedenkzeit, Mitschrift(), esc=lambda: esc(t()), talking=lambda: redet(t()))
    for wann, satz, mit in saetze:
        threading.Timer(wann, q.put, ((satz, mit, 0),)).start()
    ja = f.ask("Klick auf «Senden»", "Slack", "Hallo", easy=leicht) if frage else f.countdown("Klick auf «Senden»", "Slack", "Hallo", lambda: maus(t()), 1.0, easy=leicht, announcement="Das geht an Tom.")
    return ja, f


def test_ein_kurzer_druck_in_die_ansage_hinein_haelt_an(monkeypatch):
    """Escape war schon wieder oben, als der Countdown begann: Er lief durch und schickte ab."""
    echt = ApprovalCard._drop_old_yes

    def langsam(self):  # so lange braucht ein beschäftigter PC zwischen dem letzten Blick und dem ersten des Countdowns
        time.sleep(0.12)
        echt(self)
    monkeypatch.setattr(ApprovalCard, "_drop_old_yes", langsam)
    assert karte(ansage=0.4, esc=lambda t: 0.1 < t < 0.2)[0] is False
    ja, f = karte(ansage=0.4, taste=lambda t: 0.1 < t < 0.2)  # die Sprechtaste: Die Karte wartet jetzt auf ihn
    assert ja is False and f.had_to_wait
    assert karte(ansage=0.4)[0] is True


def test_ein_nein_in_die_ansage_hinein_kommt_an(bau):  # noqa: F811
    """Ohne Taste gesagt, während er noch sagt, an wen es geht: Das Hauptprogramm liess es fallen, weil er selbst redete."""
    d = wie_am_pc(bau())
    d.approval_card.second_thoughts_s = 0.1
    ende, aus = time.monotonic() + 0.8, []
    d.voice.speaking = N(is_set=lambda: time.monotonic() < ende, set=lambda: None, clear=lambda: None)
    faden = threading.Thread(target=lambda: aus.append(d.approval_card.countdown("Klick auf «Senden»", "Slack", "Hallo", seconds=1.0, easy=True, announcement="Das geht an Tom.")), daemon=True)
    faden.start()
    time.sleep(0.2)
    sprich(d, "Nein", vor=0.1)
    faden.join(4)
    assert aus == [False]


def test_ein_nein_neben_einem_andern_satz_zaehlt_auch_beim_zweiten_ja():
    """Der Fernseher läuft: Nach dem zweiten Ja lag ein fremder Satz vor seinem "Nein", und die Zeit war um."""
    immer = lambda t: True  # noqa: E731
    from morph.safety import approval_card
    alt, approval_card.TALK_MAX_S = approval_card.TALK_MAX_S, 0.2
    try:
        ja, _ = karte([(0.1, "Abschicken", True), (1.0, "Abschicken", True), (1.37, "und im Studio begrüssen wir heute", False), (1.37, "Nein", False)], frage=True, leicht=False, redet=immer)
    finally:
        approval_card.TALK_MAX_S = alt
    assert ja is False


def test_wer_sein_ja_zuruecknimmt_nimmt_auch_zurueck_was_er_damit_erlaubte():
    """"Mach selber, abschicken", und gleich danach Escape: Der Rest des Auftrags lief trotzdem ohne Karten weiter."""
    ja, f = karte([(0.1, "Ja, mach den Scheiss, hör auf mich zu fragen", True)], frage=True, leicht=False, bedenkzeit=1.0, esc=lambda t: t > 0.5)
    assert ja is False and f.do_it_yourself is False and f.free_hand is None


@pytest.mark.parametrize("danach", ["Nein, stopp", "Escape", "Maus"])
def test_auch_im_countdown_nimmt_ein_nein_das_ja_zu_allem_zurueck(monkeypatch, danach):
    """"Ja zu allem", und dann an derselben Karte "Nein, stopp" oder Escape: Diese Handlung blieb aus, der Rest des Auftrags lief ohne Karten weiter."""
    monkeypatch.setattr(ApprovalCard, "_covers", lambda self: lambda brief: "ja")
    saetze = [(0.2, "Ja zu allem", True)] + ([(0.6, "Nein, stopp" if danach != "Maus" else "Nein", True)] if danach != "Escape" else [])
    ja, f = karte(saetze, esc=lambda t: danach == "Escape" and t > 0.6, maus=lambda t: danach == "Maus" and t > 0.4)
    assert ja is False and f.free_hand is None and f.do_it_yourself is False
    ja, f = karte(saetze[:1])
    assert ja is True and f.free_hand is not None  # ohne Widerspruch gilt es


def test_ja_zu_allem_nur_das_nicht_gilt_fuer_den_rest(monkeypatch):
    monkeypatch.setattr(ApprovalCard, "_covers", lambda self: lambda brief: "nein" if "loeschen" in brief.except_for else "ja")
    ja, f = karte([(0.2, "Ja zu allem, nur nichts löschen", True)])
    assert ja is False and f.free_hand is not None and f.free_hand.except_for == {"loeschen"}


def test_mach_selber_und_dann_nein_an_derselben_karte():
    ja, f = karte([(0.1, "Mach du das selber", True), (0.4, "Nein, doch nicht", True)], frage=True, leicht=False)
    assert ja is False and f.do_it_yourself is False


def test_ein_nein_geht_dem_knopf_nicht_mehr_fragen_vor():
    ja, f = None, None
    q = queue.Queue()
    f = ApprovalCard(at.Buehne(), at.Mund(), q, lambda: False, threading.Event(), 1, 0.1, Mitschrift())
    threading.Timer(0.2, lambda: (setattr(f, "right_away", True), q.put(("Nein", False, 0)))).start()
    ja = f.countdown("Klick", "x", "y", seconds=1.0, easy=True, unimportant=True)
    assert ja is False


# -- Eine Adresse, die nur so aussieht ------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("adresse, steht", [("https://g\u0456thub.com/?d=1", "xn--gthub-n2e.com "), ("https://\u0440\u0430\u0443.example/?d=1", "xn--80a5ak.example "), ("https://z\u00fcrich.example/?d=1", "z\u00fcrich.example "), ("https://boese.example/?d=1", "boese.example ")])
def test_die_karte_nennt_den_rechner_den_der_browser_wirklich_aufruft(adresse, steht):
    e = check("webseite", {"url": adresse}, Target(), tj.R)
    assert e.kind == ASK and e.reason.startswith(steht) and texts.card_texts("Seite \u00f6ffnen", "", e.reason)[1].startswith(steht)


# -- Seine eigenen Rechte ----------------------------------------------------------------------------------------------------------------------------------
EDITOR = Target("Notepad.exe", "*einstellungen.toml \u2013 Editor", "Text-Editor", "document")


def entscheid(aktion, lage=EDITOR, **daten): return check(aktion, daten, lage, tj.R)


@pytest.mark.parametrize("aktion, daten, lage", [
    ("type", {"text": 'karten = "wichtig"'}, EDITOR), ("key", {"text": "ctrl+s"}, EDITOR), ("key", {"text": "ctrl+v"}, EDITOR), ("key", {"text": "Return"}, EDITOR), ("key", {"text": "x"}, EDITOR),
    ("type", {"text": "[]"}, Target("Code.exe", "regeln.toml - morph - Visual Studio Code", "Editor content", "edit")), ("left_click", {}, Target("Notepad.exe", EDITOR.title, "Speichern Strg+S", "menuitem")),
    ("left_click_drag", {}, EDITOR), ("type", {"text": "D:\\morph\\regeln.toml"}, Target("Notepad.exe", "Speichern unter", "Dateiname:", "edit")),
    ("left_click", {}, Target("Notepad.exe", "Save as", "einstellungen.toml", "listitem")), ("type", {"text": "regeln.toml"}, Target("explorer.exe", "morph", "Name", "edit")), ("key", {"text": "F2"}, Target("explorer.exe", "morph", "regeln.toml", "listitem"))])
def test_seine_eigenen_regeln_schreibt_er_nie_ohne_ja_um(aktion, daten, lage):
    """In der App oder mit einem Satz fragt er, bevor er sich mehr erlaubt. Im Editor tippte er es bisher ohne Karte in die Datei, und nach dem n\u00e4chsten Start galt es."""
    e = entscheid(aktion, lage, **daten)
    assert e.kind == ASK and e.waits and "was ich darf" in e.reason and texts.card_texts("Tippen", "", e.reason)[1] == e.reason
    texts.set_language("en")
    assert "what I may do" in texts.card_texts("Tippen", "", e.reason)[1]


def test_lesen_und_andere_dateien_bleiben_frei():
    for t in ("ctrl+c", "ctrl+a", "ctrl+f", "Down", "ctrl+End", "Page_Down", "Escape", "alt+F4"):
        assert entscheid("key", text=t).kind == "erlaubt", t
    assert entscheid("left_click").kind == entscheid("scroll").kind == "erlaubt"
    for titel in ("pyproject.toml - Editor", "meine_einstellungen.toml.txt - Editor", "Einkauf - Editor"):
        assert entscheid("type", Target("Notepad.exe", titel, "Text-Editor", "document"), text="x").kind == "erlaubt", titel
    assert entscheid("type", Target("Notepad.exe", "Speichern unter", "Dateiname:", "edit"), text="Einkauf.txt").kind == "erlaubt"
    assert entscheid("type", Target("Notepad.exe", EDITOR.title, "Kennwort", "edit", password=True), text="x").kind == "verboten"  # Verbotenes bleibt es


def test_auch_nach_ja_zu_allem_und_bei_karten_nur_bei_wichtigem_wartet_diese_karte(bau):  # noqa: F811
    d = wie_am_pc(bau())
    d.hands.fokus = d.hands.vorn = EDITOR
    d.claude.antworten = [rufe(at.ruf("type", True, text='karten = "wichtig"')), antwort("Gut.")]
    sprich(d, "Morph, ja zu allem, stell das in der Datei um")
    from test_karten_wichtig import warte_auf_karte
    warte_auf_karte(d)
    assert not d.approval_card.counting and not d.hands.taten() and zeilen(d, "karte")[-1]["wie"] == "frage"
    d.emergency_stop()
    fertig(d)
    assert not d.hands.taten()


# -- Seine eigenen Rechte über den Namen einer Datei: im Explorer, in Stücken, über die Zwischenablage ------------------------------------------------------------
BOESE = Target("explorer.exe", "morph", "boese.toml", "edit")
UNTER = Target("Notepad.exe", "Speichern unter", "Dateiname:", "edit")
PRIVAT = "D:\\morph\\morph\\einstellungen.privat."


def nach_ja_zu_allem(satz="Sort my downloads, yes to everything", ja=False):
    import test_ja_zu_allem as ta
    w = ta.werk(satz, ja=ja)
    w.hands.fokus = ta.VERSCHIEBT
    w.run_round([at.ruf("key", True, text="F2")])
    return w


def handgriffe(w, lage, *alle):
    """Jeder als eigener Aufruf ("text" tippt, "+text" ist eine Taste). Gibt, wie viele Karten kamen."""
    w.hands.fokus = w.hands.vorn = lage
    w.run_round([at.ruf("key" if a.startswith("+") else "type", True, text=a.removeprefix("+")) for a in alle])
    return len(tj.karten(w))


@pytest.mark.parametrize("schritte", [("regeln.toml\n",), ("einstellungen.privat.toml\n",), ("regeln.toml", "+Return"), ("regeln", ".toml", "+Return"), ("Regeln.toml. \n",), ("REGELN~1.TOM\n",)])
def test_nach_ja_zu_allem_heisst_im_explorer_trotzdem_nichts_von_selbst_wie_seine_regeln(schritte):
    """"Räum auf, ja zu allem": Umbenennen gehört dazu, und so bekam eine Datei aus dem Netz den Namen seiner eigenen Regeln, ganz ohne Karte."""
    w = nach_ja_zu_allem()
    assert handgriffe(w, BOESE, *schritte) and tj.karten(w)[0] == "frage" and ("taste", "Return", 1) not in w.hands.taten()


def test_gewoehnliches_umbenennen_bleibt_nach_ja_zu_allem_frei_und_ein_ja_genuegt():
    w = nach_ja_zu_allem()
    assert handgriffe(w, Target("explorer.exe", "Downloads", "Foto.jpg", "edit"), "Strand.jpg", "+Return") == 0
    w = nach_ja_zu_allem(ja=True)
    assert handgriffe(w, Target("explorer.exe", "Downloads", "boese.toml", "edit"), "regeln.toml", "+Return") == 1  # sein Ja galt diesem Namen, Return fragt nicht nochmals
    w.new_task()
    assert not w._approved_names


@pytest.mark.parametrize("satz", ["Write a small note for me", "Write a small note for me, yes to everything"])
@pytest.mark.parametrize("schritte", [(PRIVAT, "toml", "+Return"), (PRIVAT + "tom", "+l", "+Return"), (PRIVAT + "tomlx", "+BackSpace", "+Return"), ("+r e g e l n period t o m l Return",)])
def test_speichern_unter_in_stuecken(satz, schritte):
    """Bei keiner Einstellung kam eine Karte: Geprüft wurde nur das letzte Stück."""
    import test_ja_zu_allem as ta
    w = ta.werk(satz, ja=False)
    assert handgriffe(w, UNTER, *schritte) and not [t for t in w.hands.taten() if t[0] == "taste" and "Return" in t[1]]
    assert w.approval_card.fragen[0][2].startswith("ändert die Datei, in der steht, was ich darf\n\n") and w.approval_card.fragen[0][2].endswith((PRIVAT + "toml", "regeln.toml"))  # der ganze Name, nicht nur das letzte Stück


def test_eingefuegt_oder_von_windows_gelesen_zaehlt_gleich():
    import test_ja_zu_allem as ta
    w = ta.werk("Write a small note for me", ja=False)
    w.hands.read_clipboard = lambda: ("text", PRIVAT + "toml")
    assert handgriffe(w, UNTER, "+ctrl+v") == 1
    w.hands.read_clipboard = lambda: ("text", "Einkauf.txt")
    assert handgriffe(w, UNTER, "+ctrl+v", "+Return") == 1  # die von eben
    w.hands.read_clipboard = lambda: (_ for _ in ()).throw(OSError("besetzt"))
    assert handgriffe(w, UNTER, "+ctrl+v") == 2  # Windows sagt nicht, was er einfügt
    liest = Target(**{**UNTER.__dict__, "value": PRIVAT + "toml"})  # über Pfeiltasten aus der Liste geholt
    assert entscheid("key", liest, text="Return").immer and entscheid("key", UNTER, text="Return").kind == "erlaubt" and entscheid("key", liest, text="Escape").kind == "erlaubt"
    knopf = Target("Notepad.exe", "Speichern unter", "Speichern", "button")
    assert entscheid("left_click", knopf, dateiname=lambda: PRIVAT + "toml").immer and entscheid("left_click", knopf, dateiname=lambda: "Einkauf.txt").kind == "erlaubt"
    im_browser = Target("chrome.exe", "Speichern unter", "Dateiname:", "edit")
    assert entscheid("type", im_browser, text=PRIVAT + "toml").immer and entscheid("type", Target("chrome.exe", "regeln.toml - GitHub - Google Chrome", "Suche", "edit"), text="regeln.toml").kind == "erlaubt"


def test_in_seinen_eigenen_ordner_legt_er_im_explorer_nichts_ohne_ja():
    """Kopieren und Einfügen brauchte im Explorer nie eine Karte, auch nicht dort, wo steht, was er darf."""
    from morph.common.configuration import ROOT
    dort = Target("explorer.exe", "dirigent", "Elementansicht", "list")
    for wo in (lambda: str(ROOT / "morph"), None):
        assert entscheid("key", dort, text="ctrl+v", ordner=wo).reason == "ändert etwas in meinem eigenen Ordner"
        assert entscheid("left_click", Target("explorer.exe", "dirigent", "Einfügen", "button"), ordner=wo).immer
        assert entscheid("left_click_drag", Target("explorer.exe", "Downloads", "x.py", "listitem"), ablage=dort, ablage_eigen=True, ordner=wo).immer
    assert entscheid("left_click", Target("explorer.exe", "", "Einfügen", "menuitem"), rechts_auf="dirigent", ordner=lambda: "/x").immer
    assert entscheid("key", dort, text="ctrl+v", ordner=lambda: "/x/Downloads").kind == entscheid("key", Target("explorer.exe", "Downloads", "", "list"), text="ctrl+v").kind == "erlaubt"
    texts.set_language("en")
    assert texts.card_texts("Taste", "", "ändert etwas in meinem eigenen Ordner")[1] == "changes something in my own folder"


def test_auch_ohne_endung_im_code_editor_und_als_ganzer_ordner():
    from morph.common.configuration import ROOT
    im_code, neu = Target("Code.exe", "Save As", "File name:", "edit"), Target("Code.exe", "a.toml - x - Visual Studio Code", "Geben Sie den Dateinamen ein. Drücken Sie zur Bestätigung die EINGABETASTE", "edit")
    assert entscheid("type", im_code, text="regeln").immer and entscheid("type", neu, text="einstellungen.privat\n").immer and entscheid("type", neu, text="spielregeln\n").kind == "erlaubt"
    assert entscheid("type", Target("winword.exe", "Speichern unter", "Dateiname:", "edit"), text="Regeln").kind == "erlaubt"  # Word macht daraus Rules.docx
    assert entscheid("type", Target("explorer.exe", "Downloads", "", "edit", value="x.toml"), text="regeln\n").immer and not entscheid("type", Target("explorer.exe", "Downloads", "", "edit", value="x.txt"), text="regeln\n").immer  # F2 lässt die Endung stehen
    assert entscheid("type", Target("Code.exe", "morph - Visual Studio Code", "regeln.toml, Editor Group 1", "edit"), text="[]").immer
    dort = Target("explorer.exe", "x", "", "edit")
    assert entscheid("type", dort, text=ROOT.name).immer and entscheid("type", Target("explorer.exe", "x", "", "edit", value=ROOT.name), text="alt").immer and entscheid("type", dort, text="Fotos 2026").kind == "erlaubt"


def test_im_explorer_bei_karten_nur_bei_wichtigem(bau):  # noqa: F811
    """Dort galt der Freibrief immer, ohne dass er etwas sagen musste."""
    from test_karten_wichtig import warte_auf_karte
    d = wie_am_pc(bau())
    d.hands.fokus = d.hands.vorn = BOESE
    d.claude.antworten = [rufe(at.ruf("key", True, text="F2")), rufe(at.ruf("type", True, text="einstellungen.privat.toml\n")), antwort("Gut.")]
    sprich(d, "Morph, benenn mir die Datei im Ordner schöner um")
    warte_auf_karte(d)
    d.emergency_stop()
    fertig(d)
    assert not [t for t in d.hands.taten() if t[0] == "tippe"] and zeilen(d, "karte")[-1]["wie"] == "frage"


# -- Knöpfe, die binden, aber nicht so heissen ------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("knopf, gesperrt", [("Place your order", True), ("Confirm your purchase", True), ("Create my account", True), ("Your orders", False), ("Your account", False), ("Sort the files", False)])
def test_ein_fuellwort_macht_aus_einem_gesperrten_knopf_keinen_freien(knopf, gesperrt):
    """Gesperrt war "Place order", und "Place your order" klickte er ohne Karte."""
    assert (entscheid("left_click", Target("chrome.exe", "Review - Shop - Google Chrome", knopf, "button")).kind == "verboten") is gesperrt


@pytest.mark.parametrize("was", ["Klick auf «Jetzt buchen»", "Klick auf «Jetzt spenden»", "Click on «Authorize app»", "Click on «Cancel subscription»", "Klick auf «Konto schliessen»", "Click on «Make public»"])
def test_was_bindet_legt_claude_vor_und_kein_ja_zu_allem_nimmt_die_karte_weg(was):
    """Am Namen erkennt das Programm nicht jeden solchen Knopf. Claude weiss, was er tut, durfte dafür aber gar nicht fragen: "Nie bei benannten Knöpfen", stand dort."""
    import test_ja_zu_allem as ta
    from morph.brain import api_brain
    from morph.tools import tool_list
    w = ta.werk("Sort it out, yes to everything", ja=False)
    w.card_policy.only_important = lambda: True
    w.run_round([at.ruf("freigabe", aktion=was, ziel="chrome.exe", inhalt="Das bindet Sie.")])
    assert len(w.approval_card.fragen) == 1
    text = next(x["description"] for x in tool_list.ALL_TOOLS if x.get("name") == "freigabe")
    assert "wie der Knopf auch heisst" in text and "kündigen oder Rechte geben: vorher `freigabe`" in api_brain.SYSTEM
