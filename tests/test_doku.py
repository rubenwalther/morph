"""README und docs/ gegen das Programm: Jeder Link trifft, jede Einstellung steht mit ihrer Vorgabe da, und jeder Satz, den die Doku als Befehl nennt, geht wirklich.

Im eigenen Repo liegen die Vorlagen in werkbank/oeffentlich/, in der öffentlichen Fassung README.md und docs/ selbst."""
import re
import tomllib

import pytest

from dirigent import konfig, weiche
from dirigent.fuehrung import fuehrwort, soll_selbst
from dirigent.machselber import ja_zu_allem
from dirigent.tempo import will_sorgfalt

VORLAGEN = konfig.WURZEL / "werkbank" / "oeffentlich"
WO = VORLAGEN if VORLAGEN.exists() else konfig.WURZEL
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
        da = name in SEITEN or (WO / name).exists() or (konfig.WURZEL / name).exists()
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
    echt = tomllib.loads(lies(WO / "einstellungen.toml"))
    doku = tabellen(SEITEN["docs/configuration.md"])
    assert set(doku) == set(echt)
    for teil, werte in echt.items():
        if teil == "seiten":
            continue
        assert set(doku[teil]) == set(werte), teil
        for name, wert in werte.items():
            assert tomllib.loads(f"x = {doku[teil][name]}")["x"] == wert, (teil, name)


def test_die_doku_nennt_keine_einstellung_die_das_programm_nicht_liest():
    code = "\n".join(p.read_text(encoding="utf-8") for p in (konfig.WURZEL / "dirigent").glob("*.py"))
    fehlt = [f"[{teil}] {name}" for teil, namen in tabellen(SEITEN["docs/configuration.md"]).items() for name in namen if not re.search(rf"[\"']{name}[\"']", code)
             and not re.search(rf"[\"']{re.sub('_(?:de|en)$', '_', name)}{{", code)]  # je Sprache zusammengesetzt: f"stimme_{{sprache}}"
    assert not fehlt


# Was die Tabellen in usage.md nennen und nicht weiche.verstehe allein entscheidet: Es gilt nur in seiner Lage (Karte, laufender Auftrag, offene Frage).
IN_SEINER_LAGE = {
    "Faster!", "Hurry up", "Schneller!", "Beeil dich", "Do it differently", "Mach es anders",  # während er arbeitet (alltag.py)
    "Stop, take the other lecture", "Stopp, nimm die andere Vorlesung",
    "The second one", "Die zweite", "Keep yours", "Bleib bei deiner",  # nach dem Vorspielen (stimmen.py)
    "Den zweiten", "2", "Physics", "Physik",  # Antwort auf "Which chat?" (chat.py)
    "Do that again", "Mach das nochmal", "The same, but with Chrome", "Dasselbe, aber mit Chrome",  # nochmal.py
    "File the invoice as always", "Leg die Rechnung ab wie immer",  # nur mit einem gelernten Ablauf (gelernt.py)
    "Summarize this document", "Read the whole page", "Fass das Dokument zusammen", "Lies die ganze Seite",  # Claude nimmt das Werkzeug dokument
    "Delete the unnecessary lines in this file", "Replace Monday with Tuesday everywhere", "Undo that", "Lösch die unnötigen Zeilen in dieser Datei", "Ersetz überall Montag durch Dienstag", "Mach das rückgängig",  # und text_aendern
    "Clean up my desktop", "Sort my downloads", "Put the screenshots into one folder", "Räum meinen Desktop auf", "Sortier meine Downloads", "Tu die Screenshots in einen Ordner",  # und dateien (test_dateien.py)
    "That was wrong, I meant the other folder", "Das war falsch, ich meinte den anderen Ordner",  # gewöhnlicher Auftrag, nur notiert
}
FRAGT_ER_SELBST = {"Did you mean ...?", "Shall I do that?", "Which chat?", "Morph, ..."}


def geht(satz: str) -> bool:
    s = satz.replace(" ...", " how a heat pump works").removeprefix("Morph, ")
    return (weiche.verstehe(s, PROGRAMME.__contains__, ["morph", "dirigent"]).art not in ("frei", "leer") or bool(weiche.freigabe_wort(s)) or weiche.ja_leicht(s)
            or weiche.ja_zum_angebot(s) or weiche.ja_mit_namen(s) or bool(fuehrwort(s)) or soll_selbst(s) or will_sorgfalt(s) or weiche.will_dranbleiben(s) or ja_zu_allem(s) is not None)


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
def test_die_festen_befehle_im_readme(satz, art):
    assert f'"{satz}"' in SEITEN["README.md"], "steht nicht mehr im README: hier auch wegnehmen"
    assert weiche.verstehe(satz, PROGRAMME.__contains__, ["morph", "dirigent"]).art == art


def test_was_nur_in_seiner_lage_gilt():
    """Sätze aus README, usage.md und changelog.md, die nicht weiche.verstehe erkennt, sondern die Datei, die dafür da ist."""
    from dirigent import absicht, gelernt, nochmal
    alles = "".join(SEITEN[s] for s in ("README.md", "docs/usage.md", "docs/changelog.md"))
    for satz in ("Do that again", "The same, but with Chrome"):
        assert f'"{satz}' in alles and nochmal.deute(satz), satz
    assert absicht.zeigen_oder_tun("Where do I change the resolution?") == "zeigen" and absicht.zeigen_oder_tun("No, you do it") == "tun"
    ablauf = {"name": "file an invoice", "titel": "File an invoice", "wofuer": "", "schritte": ["save the attachment"]}
    assert gelernt.gemeint([ablauf], "File the invoice as always") == [ablauf]


def test_pruef_dich_prueft_so_viel_wie_es_heisst():
    from dirigent import selbsttest
    zahl = len(re.findall(r"(?m)^@pruefung\(", (konfig.WURZEL / "dirigent" / "selbsttest.py").read_text(encoding="utf-8")))
    assert selbsttest.pruefung and zahl > 25 and all("more than 25 things" in SEITEN[s] for s in ("README.md", "docs/usage.md", "docs/changelog.md"))


def test_was_man_zum_merkzettel_sagt(tmp_path):
    from test_zettel_griff import zettel
    for satz in ("Tick off the second one", "Cross out the second one"):
        assert f'"{satz}"' in SEITEN["docs/changelog.md"] or f'"{satz.lower()}"' in SEITEN["docs/usage.md"], satz
        assert zettel().griff(satz) is not None, satz


def test_die_saetze_in_safety_gehen():
    for satz in ("Morph, do it anyway", "Morph, yes, do it", "Morph, send it"):
        assert f'"{satz}"' in SEITEN["docs/safety.md"] and weiche.ja_mit_namen(satz.removeprefix("Morph, ")), satz
    for satz in ("yes", "okay", "do it"):
        assert weiche.ja_leicht(satz), satz
    for satz in ("Send it?", "Is that right?", "Looks good"):
        assert not weiche.ja_leicht(satz) and weiche.freigabe_wort(satz) != "ja", satz
    for satz in ("Payment-word block off", "Payment-word block on"):
        assert weiche.verstehe(satz).art == "zahlwoerter", satz


def test_wer_vorausdenken_verschweigt_verschweigt_zu_viel():
    """Das erste Bild geht hinaus, bevor der Satz fertig ist. Das steht im README, in privacy.md und in der Einstellung, samt Schalter."""
    for seite in ("README.md", "docs/privacy.md", "docs/changelog.md"):
        assert "vorausdenken = false" in SEITEN[seite] and re.search(r"while you are still (?:speaking|talking)", SEITEN[seite]), seite
        assert "Open Spotify" in SEITEN[seite], seite  # auch, wenn es nur ein fester Befehl war


def test_die_eigene_anleitung_wird_nirgends_abgeschnitten():
    """anleitung.py liest je Abschnitt höchstens HOECHSTENS Zeichen: Was darüber geht, wüsste er nicht. Im Changelog dürfen nur die alten Versionen fehlen."""
    from dirigent import anleitung
    alle = anleitung.abschnitte()
    assert not [k for k, t in alle.items() if len(t) >= anleitung.HOECHSTENS and k != "What is new"]
    assert "## Version 8" in alle["What is new"]
