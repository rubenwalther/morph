"""README und docs/ gegen das Programm: Jeder Link trifft, jede Einstellung steht mit ihrer Vorgabe da, und jeder Satz, den die Doku als Befehl nennt, geht wirklich.

Im eigenen Repo liegen die Vorlagen in werkbank/oeffentlich/, in der öffentlichen Fassung README.md und docs/ selbst."""
import re
import tomllib

import pytest

from morph.common import configuration
from morph.language import understanding
from morph.overlay.guide import guide_word, should_do_it
from morph.safety.free_hand import yes_to_everything
from morph.brain.effort import wants_care

pytestmark = pytest.mark.schlank  # hier geht es um die Vorlage
VORLAGEN = configuration.ROOT / "werkbank" / "oeffentlich"
WO = VORLAGEN if VORLAGEN.exists() else configuration.ROOT
WERTE = {"PRODUKT": "Morph", "WECKWORT": "morph", "ORDNER": "morph", "GITHUB": "wer/was", "AUTOR": "wer", "LIZENZEN": "", "NAME": "Morph", "BEFEHL": "morph"}
PROGRAMME = {"spotify", "chrome", "brave", "paint", "word", "calculator", "vs code"}
ZEICHEN = re.compile(r"<!--.*?-->", re.S)  # nie in der fertigen Fassung


def lies(pfad) -> str:
    return re.sub(r"\{\{([A-Z_]+)\}\}", lambda m: WERTE[m[1]], ZEICHEN.sub("", pfad.read_text(encoding="utf-8")))


SEITEN = {p.relative_to(WO).as_posix(): lies(p) for p in (WO / "README.md", WO / "SECURITY.md", *sorted((WO / "docs").glob("*.md")))}
SEITEN["docs/ten-tasks.md"] = lies(WO / ("ten-tasks.md" if WO == VORLAGEN else "docs/ten-tasks.md"))


def anker(text: str) -> set[str]:
    """Die Anker, die GitHub aus den Überschriften macht: klein, ohne Satzzeichen, Leerzeichen werden Striche."""
    ohne_code = re.sub(r"```.*?```", "", text, flags=re.S)
    return {re.sub(r"[^\w\- ]", "", re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", k).lower()).strip().replace(" ", "-") for k in re.findall(r"(?m)^#{1,6} +(.+?)\s*$", ohne_code)}


@pytest.mark.parametrize("seite", SEITEN)
def test_jeder_link_trifft(seite):
    falsch = []
    for ziel in re.findall(r"\]\(([^)\s]+)\)", re.sub(r"```.*?```", "", SEITEN[seite], flags=re.S)):
        if re.match(r"https?://", ziel):
            continue
        datei, _, stelle = ziel.partition("#")
        teile = [*seite.split("/")[:-1], *datei.split("/")] if datei else seite.split("/")
        while ".." in teile:
            i = teile.index("..")
            del teile[i - 1:i + 1]
        name = "/".join(teile)
        da = name in SEITEN or (WO / name).exists() or (configuration.ROOT / name).exists()
        if not da or stelle and stelle not in anker(SEITEN.get(name, "")):
            falsch.append(ziel)
    assert not falsch


def tabellen(text: str) -> dict[str, dict[str, str]]:
    """configuration.md: je Abschnitt `[name]` die Zeilen "| `schluessel` | `vorgabe` | ..."."""
    aus = {}
    for m in re.finditer(r"(?ms)^## `\[(\w+)\]`[^\n]*\n(.*?)(?=^## |\Z)", text):
        aus[m[1]] = dict(re.findall(r"(?m)^\| `(\w+)` \| `([^`]*)` \|", m[2]))
    return aus


def test_jede_einstellung_steht_mit_ihrer_vorgabe_in_der_doku():
    echt = tomllib.loads(re.sub(r"(?m)^# (?=\w+ = )", "", lies(WO / "einstellungen.toml")))  # Experimente stehen dort auskommentiert (test_einstellungen.py)
    doku = tabellen(SEITEN["docs/configuration.md"])
    assert set(doku) == set(echt)
    for teil, werte in echt.items():
        if teil == "seiten":
            continue
        assert set(doku[teil]) == set(werte), teil
        for name, wert in werte.items():
            assert tomllib.loads(f"x = {doku[teil][name]}")["x"] == wert, (teil, name)


def test_die_doku_nennt_keine_einstellung_die_das_programm_nicht_liest():
    code = "\n".join(p.read_text(encoding="utf-8") for p in (configuration.ROOT / "morph").rglob("*.py"))
    fehlt = [f"[{teil}] {name}" for teil, namen in tabellen(SEITEN["docs/configuration.md"]).items() for name in namen if not re.search(rf"[\"'](?:{teil}\.)?{name}[\"']", code)
             and not re.search(rf"[\"']{re.sub('_(?:de|en)$', '_', name)}{{", code)]  # je Sprache zusammengesetzt: f"stimme_{{sprache}}"
    assert not fehlt


# Was die Tabellen in usage.md nennen und nicht understanding.understand allein entscheidet: Es gilt nur in seiner Lage (Karte, laufender Auftrag, offene Frage).
IN_SEINER_LAGE = {
    "Faster!", "Hurry up", "Schneller!", "Beeil dich", "Do it differently", "Mach es anders",  # während er arbeitet (everyday.py)
    "Stop, take the other lecture", "Stopp, nimm die andere Vorlesung",
    "The second one", "Die zweite", "Keep yours", "Bleib bei deiner",  # nach dem Vorspielen (voices.py)
    "Den zweiten", "2", "Physics", "Physik",  # Antwort auf "Which chat?" (chat_connection.py)
    "Do that again", "Mach das nochmal", "The same, but with Chrome", "Dasselbe, aber mit Chrome",  # once_more.py
    "File the invoice as always", "Leg die Rechnung ab wie immer",  # nur mit einem gelernten Ablauf (routine_matching.py)
    "Summarize this document", "Read the whole page", "Fass das Dokument zusammen", "Lies die ganze Seite",  # Claude nimmt das Werkzeug dokument
    "Delete the unnecessary lines in this file", "Replace Monday with Tuesday everywhere", "Undo that", "Lösch die unnötigen Zeilen in dieser Datei", "Ersetz überall Montag durch Dienstag", "Mach das rückgängig",  # und text_aendern
    "Clean up my desktop", "Sort my downloads", "Put the screenshots into one folder", "Räum meinen Desktop auf", "Sortier meine Downloads", "Tu die Screenshots in einen Ordner",  # und dateien (test_dateien.py)
    "Write at nine instead of at eight", "Schreib um neun statt um acht", "Talk a bit faster", "Red etwas schneller", "Turn off that skin around the mouse", "Mach die Haut um die Maus weg", "Use F8 as the push-to-talk key",
    "Nimm F8 als Sprechtaste", "Start with Windows from now on", "Starte ab jetzt mit Windows",  # Claude mit `text_aendern` und `einstellung` (test_textaendern.py, test_neue_fassung.py)
    "Tell me when the download is done", "Let me know when that has finished rendering", "When the video is over, open my notes", "Watch along", "What was that just now?", "Tell me every time the chat asks me something",  # und zuschauen (test_zuschauen.py)
    "Sag mir, wenn der Download fertig ist", "Gib Bescheid, wenn das gerendert hat", "Wenn das Video vorbei ist, öffne meine Notizen", "Schau mit", "Was war das eben?", "Sag mir jedes Mal Bescheid, wenn der Chat mich etwas fragt", "Beenden",
    "I still need it for five minutes", "Not yet", "Now you can", "Ich brauche sie noch fünf Minuten", "Warte noch", "Jetzt darfst du", "Wait a moment", "Warte mal",  # während er arbeitet: mouse_talk.py, Claude mit `maus`
    "You can go on", "Didn't you want to write that file?", "Du darfst weitermachen",  # gewöhnlicher Auftrag; was schon da ist, kommt mit (resume.py)
    "That was wrong, I meant the other folder", "Das war falsch, ich meinte den anderen Ordner",  # gewöhnlicher Auftrag, nur notiert
}
FRAGT_ER_SELBST = {"Did you mean ...?", "Shall I do that?", "Which chat?", "Morph, ..."}


def geht(satz: str) -> bool:
    s = satz.replace(" ...", " how a heat pump works").removeprefix("Morph, ")
    return (understanding.understand(s, PROGRAMME.__contains__, ["morph", "dirigent"]).kind not in ("frei", "leer") or bool(understanding.approval_word(s)) or understanding.is_easy_yes(s)
            or understanding.is_yes_to_offer(s) or understanding.is_yes_with_name(s) or bool(guide_word(s)) or should_do_it(s) or wants_care(s) or understanding.wants_to_keep_going(s) or yes_to_everything(s) is not None)


def test_jeder_befehl_in_den_tabellen_geht():
    """Erste und zweite Spalte: was man sagt, englisch und deutsch."""
    falsch = []
    for zeile in (SEITEN["docs/usage.md"] + SEITEN["docs/voices-and-languages.md"]).splitlines():
        spalten = zeile.split(" | ")
        if zeile.startswith("| ") and len(spalten) >= 3:
            for satz in re.findall(r'"([^"]+)"', " ".join(spalten[:2])):
                if not satz.startswith("...") and satz not in IN_SEINER_LAGE | FRAGT_ER_SELBST and not geht(satz):
                    falsch.append(satz)
    assert not falsch


@pytest.mark.parametrize("satz, art", [
    ("Chrome left and VS Code right", "anordnen"), ("Check yourself", "pruefdich"), ("What can you do?", "hilfe"),
    ("Why are you so slow?", "langsam"), ("What do my linear algebra documents say about eigenvalues?", "unterlagen"), ("Why did you do that?", "grund"), ("What can you do here?", "hier"), ("Watch me: file an invoice", "ablauf"),
    ("From now on always answer in one sentence", "gewohnheit"),
    ("Swarm: compare the price of this monitor in four shops", "schwarm"), ("Connect to the chat", "chat"), ("Think more", "denken"), ("Use Opus", "modell"),
    ("What are you doing?", "dran"), ("Go to sleep", "schlaf"), ("Always listen", "ohr"), ("Open Spotify", "oeffnen")])
def test_die_festen_befehle_in_der_doku(satz, art):
    assert any(f'"{satz}"' in text for text in SEITEN.values()), "steht nirgends mehr: hier auch wegnehmen"
    assert understanding.understand(satz, PROGRAMME.__contains__, ["morph", "dirigent"]).kind == art


def test_was_nur_in_seiner_lage_gilt():
    """Sätze aus README, usage.md und changelog.md, die nicht understanding.understand erkennt, sondern die Datei, die dafür da ist."""
    from morph.language import intents, once_more
    from morph.tasks import routine_matching
    alles = "".join(SEITEN[s] for s in ("README.md", "docs/usage.md", "docs/changelog.md"))
    for satz in ("Do that again", "The same, but with Chrome"):
        assert f'"{satz}' in alles and once_more.interpret(satz), satz
    assert intents.who_acts("No, you do it") == intents.who_acts("Do it for me") == "tun"
    ablauf = {"name": "file an invoice", "titel": "File an invoice", "wofuer": "", "schritte": ["save the attachment"]}
    assert routine_matching.meant_routines([ablauf], "File the invoice as always") == [ablauf]


def test_pruef_dich_prueft_so_viel_wie_es_heisst():
    from morph.self_checks import self_test
    zahl = len(re.findall(r"(?m)^@check\(", (configuration.ROOT / "morph" / "self_checks" / "self_test.py").read_text(encoding="utf-8")))
    assert self_test.check and zahl > 25 and all("more than 25 things" in SEITEN[s] for s in ("README.md", "docs/usage.md", "docs/changelog.md"))


def test_was_man_zum_merkzettel_sagt(tmp_path):
    from test_zettel_griff import zettel
    for satz in ("Tick off the second one", "Cross out the second one"):
        assert f'"{satz}"' in SEITEN["docs/changelog.md"] or f'"{satz.lower()}"' in SEITEN["docs/usage.md"], satz
        assert zettel().action_for(satz) is not None, satz


def test_die_saetze_in_safety_gehen():
    for satz in ("Morph, do it anyway", "Morph, yes, do it", "Morph, send it"):
        assert f'"{satz}"' in SEITEN["docs/safety.md"] and understanding.is_yes_with_name(satz.removeprefix("Morph, ")), satz
    for satz in ("yes", "okay", "do it"):
        assert understanding.is_easy_yes(satz), satz
    for satz in ("Send it?", "Is that right?", "Looks good"):
        assert not understanding.is_easy_yes(satz) and understanding.approval_word(satz) != "ja", satz
    for satz in ("Payment-word block off", "Payment-word block on"):
        assert understanding.understand(satz).kind == "zahlwoerter", satz


def test_wer_vorausdenken_verschweigt_verschweigt_zu_viel():
    """Das erste Bild geht hinaus, bevor der Satz fertig ist. Das steht im README, in privacy.md und in der Einstellung, samt Schalter."""
    from morph.app import app_window
    from morph.common import settings_catalog
    assert "gehirn.vorausdenken" in app_window.SHOWN_SETTINGS and settings_catalog.SETTINGS_BY_ID["gehirn.vorausdenken"].name[1] == "Think along while you speak"  # den Schalter, auf den sie zeigen, gibt es
    assert '"Think along while you speak"' in SEITEN["README.md"] and '"Think along while you speak"' in SEITEN["docs/privacy.md"] and "[One switch](privacy.md#while-you-speak)" in SEITEN["docs/changelog.md"]
    for seite in ("README.md", "docs/privacy.md", "docs/changelog.md"):
        assert re.search(r"while you are still (?:speaking|talking)", SEITEN[seite]), seite
        assert "Open Spotify" in SEITEN[seite], seite  # auch, wenn es nur ein fester Befehl war


def test_die_startseite_sagt_in_zwanzig_sekunden_was_es_ist():
    """Vorher standen dort zwei Abschnitte Versionsgeschichte vor der Installation, und zwei der sieben ersten Beispiele waren Experimente."""
    text = SEITEN["README.md"]
    kapitel = re.findall(r"(?m)^## (.+)$", text)
    assert kapitel[:4] == ["Five tasks that work", "How it protects you", "What leaves your PC", "What you need"] and kapitel.index("Install") < kapitel.index("Experiments")
    assert not re.search(r"(?i)\bnew (?:in|since)\b|version 0\.\d", text)  # das steht in docs/changelog.md
    vorn = text[:text.index("## Install")]
    assert len(re.findall(r'(?m)^\| "', vorn)) == 5 and "xperiment" not in vorn  # die fünf gehen
    assert len(re.sub(r"\]\([^)]*\)|https?://\S+|<img[^>]*>", "", text[:text.index("## What you need")]).split()) < 420  # rund zwanzig Sekunden Überfliegen
    ab = text[text.index("## Experiments"):text.index("## Documentation")]
    assert "settings" in ab and "Experiments" in ab and "switch" in ab and ab.count("\n\n") <= 2  # ein Absatz, und wie man es einschaltet


GELAUFEN = "#what-has-run-on-windows"


def test_die_fuenf_aufgaben_brauchen_nur_was_nachweislich_jeden_tag_lief():
    """Vorher hiess es von allen fünf, sie seien täglich gelaufen, auch vom Umkreisen mit der Maus. Davon steht in der einen Liste nichts."""
    grenzen, readme = SEITEN["docs/known-limits.md"], SEITEN["README.md"]
    taeglich = " ".join(re.findall(r"(?m)^\| ([^|]+) \| every day", grenzen))
    braucht = {"types": "typing", "opens": "opening programs and pages", "windows go": "arranging windows", "card": "cards", "draws": "drawing", "circle": "circling"}
    fuenf = readme[readme.index("## Five tasks"):readme.index("## How it protects")]
    assert f"(docs/known-limits.md{GELAUFEN})" in fuenf
    for zeile in re.findall(r'(?m)^\| ".*', fuenf):
        teile = [was for wort, was in braucht.items() if wort in zeile]
        assert teile and all(was in taeglich for was in teile), zeile


def test_was_unter_windows_lief_steht_an_einer_stelle():
    """Vorher hiess es auf einer Seite "so far not tried on Windows" und auf der anderen "27 of 28 points on Windows". Jetzt gibt es eine Tabelle, und wer davon redet, zeigt darauf."""
    grenzen = SEITEN["docs/known-limits.md"]
    tafel = grenzen[grenzen.index("## What has run on Windows"):grenzen.index("## Platform")]
    assert tafel.count("\n| ") > 12 and "**Not yet, as far as the log shows:**" in tafel and re.search(r"as of \w+ \d+, 20\d\d", tafel)
    behauptet = re.compile(r"(?i)\b(?:not|never|hardly|only|little)\b[^.|]{0,60}\bon Windows\b(?! \d)|\bon Windows (?:yet|so far)\b")
    for seite, text in SEITEN.items():
        if seite == "docs/known-limits.md":
            continue
        lose = [z[:160] for z in text.splitlines() if behauptet.search(z) and GELAUFEN not in z]
        assert not lose, (seite, lose)
    rest = grenzen.replace(tafel, "")
    for wort in ("None of this has run on Windows", "have only been tested on Linux with fakes", "self-check of version"):  # was die Tabelle widerlegt, steht auch dort nicht mehr
        assert wort not in rest, wort


def test_fehlt_eine_zeile_gilt_dasselbe_wie_in_der_mitgelieferten_datei():
    """Beim Aktualisieren bleibt seine einstellungen.toml, und was neu ist, fehlt darin. Er bekommt dann dasselbe wie jemand, der heute frisch installiert."""
    import copy

    from morph.common import settings_catalog
    voll = tomllib.loads(lies(WO / "einstellungen.toml"))
    soll, anders, geprueft = settings_catalog.current_values(voll), [], 0
    for teil, name in [(t, n) for t, d in voll.items() if isinstance(d, dict) for n in d if n not in configuration.REQUIRED.get(t, {}) and (t, n) != ("versuche", "schlank")]:  # ohne diese eine Zeile ist es eine Datei aus 0.9.x (test_nochaus.py)
        ohne = copy.deepcopy(voll)
        del ohne[teil][name]
        geprueft += 1
        anders += [(teil, name, k, w, ist) for k, w in soll.items() if (ist := settings_catalog.current_values(ohne)[k]) != w]
    assert not anders and geprueft > 50


def test_die_eigene_anleitung_wird_nirgends_abgeschnitten():
    """own_manual.py liest je Abschnitt höchstens HOECHSTENS Zeichen: Was darüber geht, wüsste er nicht. Im Changelog dürfen nur die alten Versionen fehlen."""
    from morph.brain import own_manual
    alle = own_manual.sections()
    assert not [k for k, t in alle.items() if len(t) >= own_manual.MAX_CHARACTERS and k != "What is new"]
    assert "## Version 8" in alle["What is new"]
