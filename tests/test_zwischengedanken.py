"""Was laut wird und was nicht (sentence_stream.py). Die Antworten sind echt: Opus 5.6 mit Claude Code 2.1.353, am 23.12. an drei Aufträgen mit mehreren Schritten aufgenommen."""
import json

import pytest

from morph.brain import subscription_brain
from morph.common.activity import LINE_MAX, Activity
from morph.brain.sentence_stream import SentenceStream, says_the_same

RECHNUNG = [("Ich suche zuerst die Rechnung in den Downloads.", ["stand", "oeffne"]), ("", ["double_click", "warte_bis", "dokument"]), ("", ["stand", "oeffne"]), ("", ["left_click", "type", "key", "key"]),
            ("Die Stromrechnung vom November beträgt 84 Franken 35, der Betrag steht jetzt in Ihrer Haushaltstabelle beim November unter Strom. Zahlbar ist sie bis zum 31. Dezember.", ["zeichne", "stand"]),
            ("", ["stand"]),
            ("Die Stromrechnung vom November beträgt 84 Franken 35, und der Betrag steht jetzt in Ihrer Haushaltstabelle beim November unter Strom. Zahlbar ist sie bis zum 31. Dezember; die Spalte Total ist in "
             "allen Monaten noch leer.", [])]
VORTRAG = [("Ich öffne den Ordner Seminar und sehe nach, was dort liegt.", ["stand", "double_click", "elemente"]), ("Der Ordner ist noch verdeckt, ich lege die Vorgaben kurz ab.", ["fenster", "screenshot"]),
           ("Das Fenster bleibt vorn, ich gehe über den Explorer in der Taskleiste.", ["left_click", "warte_bis"]), ("Auch das greift nicht, ich öffne den Vortrag direkt beim Namen.", ["oeffne"]),
           ("", ["stand", "zeichne"]), ("Die Folien wechseln per Klick nicht, ich lese das ganze Dokument.", ["dokument"]),
           ("Es fehlen drei Dinge: ein Diagramm bei den Ergebnissen, eine Fazitfolie und drei Quellen. Die übrigen Folien liessen sich nicht aufblättern. Abgabe ist am 8. Januar.", [])]


class Lauf:
    """Spielt Claude Code: Text in Stücken, dann die Werkzeuge, am Schluss das Ergebnis. laut: was er sagt, still: was unter der Figur steht."""
    def __init__(self, uhr=None):
        self.laut, self.still, self.ton = [], [], []
        self.s = SentenceStream(self.laut.append, *([uhr] if uhr else []))
        self.s.show_thought, self.s.prepare_audio = self.still.append, self.ton.append
        self.s.start_task()
        self.l = subscription_brain.Run(self.still.append, stream=self.s)

    def teil(self, **e): self.l.on_line(json.dumps({"type": "stream_event", "event": e}))

    def reply(self, text, rufe=(), nach_plan=False):
        self.teil(type="message_start", message={})
        if text:
            self.teil(type="content_block_start", index=0, content_block={"type": "text", "text": ""})
            for i in range(0, len(text), 19):
                self.teil(type="content_block_delta", index=0, delta={"type": "text_delta", "text": text[i:i + 19]})
        for r in rufe:
            self.teil(type="content_block_start", index=1, content_block={"type": "tool_use", "id": r, "name": f"mcp__dirigent__{r}"})
            if r == "stand" and nach_plan and (satz := self.s.take_announcement()):  # wie Morph._gets_long: nur beim ersten Plan
                self.laut.append(satz)
        self.teil(type="message_stop")

    def auftrag(self, antworten):
        for n, (text, rufe) in enumerate(antworten):
            self.reply(text, rufe, nach_plan=n == 0)
        if rest := self.s.remaining(antworten[-1][0]):
            self.laut.append(rest)
        return " ".join(self.laut)


def test_echte_auftraege_laut_ist_nur_was_dem_nutzer_gilt():
    f = Lauf()
    alles = f.auftrag(VORTRAG)
    assert f.laut[0] == VORTRAG[0][0] and alles.endswith(VORTRAG[-1][0]) and len(alles) == len(VORTRAG[0][0]) + 1 + len(VORTRAG[-1][0])
    assert [t.split(",")[0] for t in f.still] == ["Der Ordner ist noch verdeckt", "Das Fenster bleibt vorn", "Auch das greift nicht", "Die Folien wechseln per Klick nicht"]


def test_echter_auftrag_das_ergebnis_kommt_nicht_zweimal():
    f = Lauf()
    alles = f.auftrag(RECHNUNG)
    assert alles.count("beträgt 84 Franken 35") == alles.count("Zahlbar") == 1 and f.laut[-1] == "Die Spalte Total ist in allen Monaten noch leer." and f.still == []


GEDANKE = "Das Fenster ging nicht auf. Ich versuche es jetzt über die Taskleiste. Dort liegt es ganz rechts."


@pytest.mark.parametrize("name", ["left_click", "oeffne", "screenshot", "folge", "dokument", "warte_bis", "einstellung", "merkzettel"])
def test_ein_gedanke_aus_mehreren_saetzen_bleibt_still(name):
    f = Lauf()
    f.reply("", ["oeffne"])
    f.reply(GEDANKE, [name])
    assert f.laut == [] and f.still == [GEDANKE]
    f.reply("Spotify ist offen, aber leer.")
    assert f.s.remaining("Spotify ist offen, aber leer.") == "Spotify ist offen, aber leer."


@pytest.mark.parametrize("name", ["zeichne", "zeige", "erklaere", "fuehre"])
def test_der_satz_zu_einer_zeichnung_kommt_sofort(name):
    f = Lauf()
    f.reply("", ["screenshot"])
    f.reply("Hier oben steht der Betrag.", [name])
    assert f.laut == ["Hier oben steht der Betrag."] and f.s.remaining("Hier oben steht der Betrag.") == ""


def test_ein_blosses_ok_neben_einer_zeichnung_bleibt_still():
    f = Lauf()
    f.reply("OK", ["zeige"])
    assert f.laut == []


def test_auch_ein_satz_hinter_der_zeichnung_gehoert_dazu():
    f = Lauf()
    f.reply("", ["screenshot"])
    f.teil(type="message_start", message={})
    f.teil(type="content_block_start", index=0, content_block={"type": "tool_use", "id": "a", "name": "mcp__dirigent__zeichne"})
    f.teil(type="content_block_delta", index=1, delta={"type": "text_delta", "text": "Rot ist, was noch fehlt."})
    f.teil(type="message_stop")
    assert f.laut == ["Rot ist, was noch fehlt."]


def test_eine_lange_antwort_beginnt_waehrend_claude_noch_schreibt():
    f = Lauf()
    f.teil(type="message_start", message={})
    for satz in ("Rot ist eine warme Farbe. ", "Blau ist dagegen kühl. ", "Dazwischen liegt Violett. "):
        f.teil(type="content_block_delta", index=0, delta={"type": "text_delta", "text": satz})
    assert f.laut == [] and f.ton == ["Rot ist eine warme Farbe.", "Blau ist dagegen kühl."]  # der Ton entsteht schon
    f.teil(type="content_block_delta", index=0, delta={"type": "text_delta", "text": "Grün"})
    assert f.laut == ["Rot ist eine warme Farbe.", "Blau ist dagegen kühl.", "Dazwischen liegt Violett."]


def test_ein_stand_ist_nur_nach_langer_stille_laut():
    t = [0.0]
    f = Lauf(lambda: t[0])
    f.reply("Ich gehe die zwölf Rechnungen durch.", ["stand"], nach_plan=True)
    t[0] = 10.0
    f.reply("Drei sind geprüft.", ["stand", "oeffne"])
    t[0] = 41.0
    f.reply("Acht sind geprüft, eine Seite fehlt.", ["stand", "oeffne"])
    assert f.laut == ["Ich gehe die zwölf Rechnungen durch.", "Acht sind geprüft, eine Seite fehlt."]


@pytest.mark.parametrize("a, b, gleich", [("Der Zug fährt um 8 Uhr ab Gleis 4.", "Der Zug fährt um 9 Uhr ab Gleis 4.", False), ("Das ist im Vertrag so erlaubt worden.", "Das ist im Vertrag so nicht erlaubt worden.", False),
                                          ("Der Betrag steht jetzt in Ihrer Tabelle.", "Der Betrag steht jetzt in Ihrer Tabelle!", True), ("Das linke Fenster ist Word.", "Das rechte Fenster ist Excel.", False), ("", "", False)])
def test_dasselbe_nur_wenn_der_sinn_gleich_ist(a, b, gleich):
    assert says_the_same(a, b) is gleich


def test_die_zeile_unter_der_figur_zeigt_den_gedanken_ganz_oder_gar_nicht():
    post = []
    g = Activity(post.append)
    g.begin("Mach das")
    g.thought("Das Fenster bleibt vorn, ich gehe über den Explorer in der Taskleiste.")
    g.does("oeffne", "Explorer")
    assert g.line() == "Das Fenster bleibt vorn"
    g.thinks()
    assert g.line() == "öffnet Explorer"
    g.thought("Das hier ist ein ziemlich langer Gedanke ohne ein einziges Komma darin.")
    assert g.line() == "öffnet Explorer" and all(len(p.get("text", "")) <= LINE_MAX for p in post)
    g.plan(["Preise vergleichen", "Tabelle schreiben"])
    g.thought("Das geht nicht.")
    assert g.line().endswith("Preise vergleichen")  # der Plan geht vor


def test_fragt_er_mitten_hinein_hoert_er_die_antwort_sofort_und_nur_sie():
    """24.12.: "Wie weit bist du?" mitten in der Arbeit, und die Antwort kam erst mit dem Ergebnis."""
    f = Lauf()
    f.reply("Ich sehe nach.", ["left_click"])
    f.s.expect_answer()  # mit dem Ergebnis dieses Klicks bekommt Claude seine Frage (everyday.interjections)
    f.reply("Zwei von fünf sind erledigt.", ["left_click"])
    f.reply("Das Menü ist noch zu.", ["left_click"])
    assert f.laut == ["Zwei von fünf sind erledigt."] and [t for t in f.still if "zu" in t]
    f.s.start_task(False)  # im zweiten Durchgang eines langen Auftrags redet er sonst erst am Schluss
    f.s.expect_answer()
    f.reply("Noch drei fehlen.", ["left_click"])
    f.reply("Weiter unten.", ["left_click"])
    assert f.laut == ["Zwei von fünf sind erledigt.", "Noch drei fehlen."] and f.s.enabled is False
