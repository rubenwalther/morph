"""Jedes Ding hat in jeder Sprache genau einen Namen, überall derselbe.
Diese Liste ist die Entscheidung: Wer einen neuen Satz schreibt, nimmt die Namen links, nie die rechts.

Geprüft wird, was der Nutzer hört und liest (texts.py, die Angebote in help_topics.py, die Doku-Vorlagen) und was Claude ihm nachspricht (die Anweisung).
Verstehen darf das Programm mehr: Wer "Zettel weg" oder "whiteboard" sagt, wird weiter verstanden (understanding.py)."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from morph.brain import subscription_brain, api_brain, local_brain  # noqa: E402
from morph.tasks import everyday  # noqa: E402
from morph.language import help_topics, understanding  # noqa: E402
from morph.common import configuration, texts  # noqa: E402
from morph.audio import hearing  # noqa: E402
from morph.tools import tool_list  # noqa: E402

# deutsch, englisch, auf Deutsch nie, auf Englisch nie
BEGRIFFE = [
    ("Tafel", "board", r"Wandtafel|Whiteboard", r"whiteboard|blackboard"),
    ("Merkzettel", "note", r"\bZettel\b|Notizzettel", r"sticky note|\bmemo\b"),
    ("Ablauf", "workflow", r"Workflow|Makro", r"\bprocedure|\broutine"),
    ("Karte", "card", r"Dialogfenster|Popup", r"\bpop-?up|confirmation (?:box|dialog|window)"),
    ("Sprechtaste", "push-to-talk key", r"Sprachtaste|Redetaste|Mikrofontaste|Push-to-talk", r"\bspeech key|\bvoice key|(?<!push-to-)\btalk key"),
    ("Unterlagen", "documents", r"Lernmaterial", r"study material"),
    ("Auftrag", "task", r"\bTasks?\b", r"\brequests?\b"),
    ("Langer Auftrag", "long task", r"Dauerauftrag", r"\blong (?:job|request)|long-running"),
    ("Durchgang", "pass", r"\bAnlauf\b|\bAnläufe\b", r"\bnew round\b|counts the rounds"),
    ("Helfer", "helper", r"\bAgent(?:en)?\b", r"\bsub-?agents?\b|\bagents\b"),
    ("Schwarm", "swarm", r"\bSwarm\b", r"\bfleet\b"),
    ("Sprechblase", "speech bubble", r"Textblase", r"text bubble|(?<!speech )\bbubble"),
    ("Figur", "figure", r"Maskottchen|\bAvatar", r"\bmascot|\bavatar|\bblob\b"),
    ("Kontingent", "quota", r"Abo-?Limit|Nutzungslimit", r"usage limits?"),
    ("Abo", "subscription", r"Abonnement", r"Claude plan|\byour plan\b"),
    ("Denkstufe", "effort", r"Denktiefe|Denkaufwand", r"thinking (?:depth|level)"),
    ("Schnellmodus", "fast mode", r"[Ss]chnelle[rnm]? Modus", r"quick mode"),
    ("Videomodus", "video mode", r"Aufnahmemodus", r"recording mode"),
    ("Stoppuhr", "stopwatch", r"Stopuhr|Stopwatch", r"stop watch"),
    ("Gewohnheit", "habit", r"Dauerregel", r"standing rule"),
    ("Weckwort", "wake word", r"Aktivierungswort", r"wakeword|hot ?word|trigger word"),
    ("Protokoll", "log", r"\bLog(?:datei|buch)?\b", r"\bprotocol\b"),
    ("Grafikkarte", "GPU", r"\bGPU\b", r"graphics card|video card"),
    ("Bildschirmfoto", "screenshot", r"\bScreenshots?\b", r"screen ?shot of the screen"),
]
BLINDEN = re.compile(r"«[^»]*»|`[^`]*`|\{\w+\}|\{\{\w+\}\}|https?://\S+|\]\([^)]*\)|\"[^\"\n]*\"|uv run morph [\w -]+")  # Befehle, Code, Adressen und Zitate
# Hier heisst das Wort etwas anderes: eine einzelne Anfrage an Claude oder aus dem Browser, nicht der Auftrag des Nutzers
ANDERS = re.compile(r"API requests?|requests? to (?:Claude|the API)|request that is already running|requests from a browser|Claude rejected the request|pull requests?", re.I)


def funde(text: str, verboten: str) -> list[str]:
    text = ANDERS.sub(" ", BLINDEN.sub(" ", text))
    return [text[max(0, m.start() - 30):m.end() + 20].replace("\n", " ") for m in re.finditer(verboten, text)]


@pytest.mark.parametrize("de, en, nie_de, nie_en", BEGRIFFE, ids=[b[0] for b in BEGRIFFE])
def test_ein_name_in_allem_was_er_sagt(de, en, nie_de, nie_en):
    for schluessel, (deutsch, englisch) in texts.TEXTS.items():
        assert not funde(deutsch, nie_de), (schluessel, f"heisst «{de}»", deutsch)
        assert not funde(englisch, rf"(?i:{nie_en})"), (schluessel, f"heisst «{en}»", englisch)


@pytest.mark.parametrize("de, en, nie_de, nie_en", BEGRIFFE, ids=[b[0] for b in BEGRIFFE])
def test_claude_bekommt_dieselben_namen(de, en, nie_de, nie_en):
    """Was in der Anweisung steht, spricht er nach."""
    for name, text in (("hirn", api_brain.SYSTEM), ("abo", subscription_brain.SUBSCRIPTION_ADDITION), ("lokal", local_brain.SYSTEM)):
        assert not funde(text, nie_de), (name, f"heisst «{de}»", funde(text, nie_de))


@pytest.mark.parametrize("de, en, nie_de, nie_en", BEGRIFFE, ids=[b[0] for b in BEGRIFFE])
def test_die_doku_nennt_es_gleich(de, en, nie_de, nie_en):
    ordner = configuration.ROOT / "werkbank" / "oeffentlich"
    ordner = ordner if ordner.exists() else configuration.ROOT  # in der öffentlichen Fassung liegt die Doku selbst da
    seiten = [ordner / "README.md", *sorted((ordner / "docs").glob("*.md"))]
    assert len(seiten) > 10
    falsch = [(p.name, zeile, f) for p in seiten if p.name != "licenses.md" for zeile, t in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) for f in funde(t, rf"(?i:{nie_en})")]
    assert not falsch, (f"heisst «{en}»", falsch)


def test_jeder_genannte_befehl_geht_und_heisst_wie_das_ding():
    """Sätze in «» sind Befehle. Sie nennen das Ding beim selben Namen: «Merkzettel zeigen», nicht «Zettel zeigen»."""
    verboten = [(de, nie_de, en, nie_en) for de, en, nie_de, nie_en in BEGRIFFE]
    for schluessel, paar in texts.TEXTS.items():
        for spalte, text in enumerate(paar):
            for satz in re.findall(r"«([^»{]+)»", text):
                for eintrag in verboten:
                    name, nie = eintrag[2 * spalte], eintrag[2 * spalte + 1]
                    assert not re.search(nie, satz, re.I if spalte else 0), (schluessel, satz, f"heisst «{name}»")
    for thema, saetze in help_topics.OFFERED_COMMANDS.items():
        assert all(understanding.understand(s, wake_words=["morph"]).kind not in ("frei", "leer") for s in saetze), thema


def test_die_schalter_heissen_in_beiden_sprachen_gleich():
    """Was Claude umstellt, und was die Erkennung als Wort kennt, trägt dieselben Namen wie die Sätze."""
    for de, en in tool_list.FIXED_SETTINGS.items():
        assert understanding.understand(de, wake_words=["morph"]).kind == understanding.understand(en, wake_words=["morph"]).kind, (de, en)
        assert not any(re.search(nie, de) for _, _, nie, _ in BEGRIFFE)
    deutsch, englisch = hearing.Ear.PROMPT_PER_LANGUAGE["de"], hearing.Ear.PROMPT_PER_LANGUAGE["en"]
    for wort in ("Stoppuhr", "Videomodus", "Merkzettel", "Tafel", "Ablauf"):
        assert wort in deutsch
    for wort in ("stopwatch", "video mode", "notes", "board", "workflow"):
        assert wort in englisch
    assert everyday.T("persistent.menue") in deutsch


def test_kein_schluessel_steht_zweimal_in_der_tabelle():
    """War ein Fehler: Der zweite gewann still, und «GPU» hiess an einer Stelle «graphics card»."""
    import ast
    baum = ast.parse((configuration.ROOT / "morph" / "common" / "texts.py").read_text(encoding="utf-8"))
    for d in (n for n in ast.walk(baum) if isinstance(n, ast.Dict)):
        namen = [k.value for k in d.keys if isinstance(k, ast.Constant)]
        assert len(namen) == len(set(namen)), {n for n in namen if namen.count(n) > 1}


def test_knoepfe_behalten_ihren_namen():
    assert '"Commit changes"' in api_brain.SYSTEM and "nie übersetzt" in api_brain.SYSTEM
