"""Ein gewöhnlicher Tag in seinen Worten, durch den ganzen Weg eines Satzes: wie man anhält, zustimmt, nachfragt, sich vorstellt und ungeduldig wird. Aus der Gegenprüfung von 0.9.1
am 23.12.2026; jeder Satz hier tat vorher etwas anderes, als er heisst."""
import copy
import queue
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
import test_ja as tj  # noqa: E402
import test_marken as tm  # noqa: E402
from morph.graphics import motion  # noqa: E402
from morph.tasks import practice_talk  # noqa: E402
from morph.common import naming  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.desktop import windows  # noqa: E402
from morph.overlay.controls import Controls  # noqa: E402
from morph.safety.approval_card import ApprovalCard  # noqa: E402
from morph.safety.free_hand import do_it_yourself  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.language.understanding import without_wake_word, understand  # noqa: E402
from test_alltag import bau, blasen, fertig, waehrend  # noqa: E402,F401
from test_kennenlernen import bis, los, schritt  # noqa: E402,F401
from test_laufen import TRIEBWERK  # noqa: E402
from program_parts import as_python, main_code, main_source  # noqa: E402


# -- 1. Er schreibt, während eine Karte wartet: Seine Sprechtaste ist die rechte Umschalttaste ------------------------------------------------------------
GROSS = ((0.3, 0.09), (0.55, 0.09))  # "WG": zweimal kurz die Umschalttaste


def karte_waehrend_er_schreibt(monkeypatch, umschalt=(), buchstaben=(), escape=None, feld_bis=0.0):
    """Eine wartende Karte zum Senden. Jeder Druck: (Sekunde, wie lange). feld_bis: So lange ist das Eingabefeld offen. Echte Karte, echte Sprechtaste, und was Windows über die
    Tasten sagt, zählt wie im Hauptprogramm sticky_marks.WindowWorld."""
    start = time.monotonic()
    t = lambda: time.monotonic() - start  # noqa: E731
    unten = lambda druecke: any(ab <= t() < ab + lang for ab, lang in druecke)  # noqa: E731
    welt, u = tm.fensterwelt(monkeypatch)
    vorher = [frozenset()]

    def tasten():
        jetzt = frozenset(({0xA1, 0x10} if unten(umschalt) else set()) | ({0x57} if unten(buchstaben) else set()))
        if jetzt != vorher[0]:
            u.tu(unten=jetzt, seither=jetzt - vorher[0])
            vorher[0] = jetzt
        return welt.inputs().keys
    bed = Controls(N())
    bed._typing_since = time.monotonic() if feld_bis else None
    f = ApprovalCard(at.Buehne(), at.Mund(), queue.Queue(), windows.TalkKey("rshift", read=lambda name: unten(umschalt)), threading.Event(), 1.6, 0.1, EventLog(None),
                 esc=lambda: escape is not None and escape <= t() < escape + 0.08)
    f.is_typing, f.other_keys = lambda: bed.is_typing() and t() < feld_bis, tasten
    return f.ask("Abschicken", "WhatsApp.Root.exe · Mama", "Hoi Mama, ich komme um acht.", easy=True), f.reason


def test_zwei_grosse_buchstaben_sind_kein_ja(monkeypatch):
    """Der Doppeltipp las nur die Sprechtaste: Wer irgendwo "WG" schrieb, während eine Karte wartete, schickte sie ab. Neben ihr lädt seit 0.9.1 ein Feld zum Schreiben ein."""
    buchstaben = [(ab + 0.03, 0.05) for ab, _ in GROSS]
    assert karte_waehrend_er_schreibt(monkeypatch, GROSS, buchstaben) == (False, "zeit")  # in irgendeinem Fenster
    assert karte_waehrend_er_schreibt(monkeypatch, GROSS, feld_bis=9) == (False, "zeit")  # im Eingabefeld, auch wenn Windows die Buchstaben nicht meldet
    assert karte_waehrend_er_schreibt(monkeypatch, GROSS, feld_bis=0.8) == (False, "zeit")  # und nichts davon gilt nach, sobald es zu ist
    assert karte_waehrend_er_schreibt(monkeypatch, GROSS, [(0.42, 0.05)]) == (False, "zeit")  # "W" klein dazwischen


def test_zweimal_tippen_bleibt_ein_ja(monkeypatch):
    assert karte_waehrend_er_schreibt(monkeypatch, GROSS)[0] is True
    assert karte_waehrend_er_schreibt(monkeypatch, GROSS, [(0.05, 0.1)])[0] is True  # was er davor schrieb, zählt nicht
    assert karte_waehrend_er_schreibt(monkeypatch, ((0.3, 0.09), (1.2, 0.09)))[0] is False  # zu weit auseinander


def test_escape_schliesst_nur_das_eingabefeld(monkeypatch):
    """Im Feld heisst Escape "doch nicht schreiben". Es verwarf auch den Entwurf auf der Karte."""
    assert karte_waehrend_er_schreibt(monkeypatch, escape=0.3, feld_bis=0.5) == (False, "zeit")
    assert karte_waehrend_er_schreibt(monkeypatch, escape=0.3) == (False, "nein")


def test_das_hauptprogramm_sagt_der_karte_was_er_drueckt():
    haupt = main_source()
    assert "self.approval_card.is_typing = lambda: self.controls.is_typing()" in haupt and as_python('self.hands.world.inputs().keys if config["tasten"]["sprechen"] in windows.ALSO_FOR_TYPING else 0') in main_code()
    assert set(windows.ALSO_FOR_TYPING) < set(windows.TALK_KEYS)  # F8 zählte sonst sich selbst als andere Taste


# -- 2. Stopp in jeder Lage ------------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def modell(bau):  # noqa: F811
    def neu(*davor):
        d = bau()
        d.tools.new_image()
        d.tools._w_zeichne([copy.deepcopy(TRIEBWERK)])
        for satz in davor:
            d.take_sentence(satz, True)
            fertig(d)
        d.stage.post.clear()
        return d
    return neu


@pytest.mark.parametrize("satz", ["Nein, stopp", "Warte mal, stopp", "Oh nein, stopp", "Stopp die Bewegung"])
def test_stopp_mit_einem_wort_davor_haelt_auch_das_modell(modell, satz):
    """Der Satz ging an Claude, der "Gut, ich mache nichts weiter" sagte (echtes Opus 5.6), und es lief weiter."""
    d = modell("Lass es laufen")
    d.take_sentence(satz, True)
    fertig(d)
    assert not d.claude.auftraege
    assert steht(d)


def steht(d): return any((p.get("aendern") or {}).get("lauf") == {"an": False} for p in d.stage.post if p["art"] == "raum")


@pytest.mark.parametrize("satz", ["Stopp", "Halt es an", "Hör auf zu drehen", "Nein, stopp"])
def test_nach_dreh_es_haelt_stopp_die_runde_an(modell, satz):
    """"Gestoppt" stand da, und das Modell drehte seine Runde zu Ende (auf der echten Seite noch gut drei Sekunden)."""
    d = modell("Dreh es")
    d.take_sentence(satz, True)
    fertig(d)
    assert not d.claude.auftraege and steht(d) and "lauf" not in next(f for _, _, f in d.tools.drawings if f["form"] == "modell")
    d.stage.post.clear()
    d.take_sentence("Halt es an", True)  # jetzt steht es: Gemeint ist etwas anderes
    fertig(d)
    assert d.claude.auftraege == ["Halt es an"] and not steht(d)


def test_stopp_die_musik_meint_nicht_das_modell(modell):
    d = modell("Lass es laufen")
    d.take_sentence("Stopp die Suche im Browser", True)
    fertig(d)
    assert d.claude.auftraege == ["Stopp die Suche im Browser"] and not steht(d)


def test_die_buehne_haelt_mit_dem_lauf_auch_die_runde_an():  # wie sie ausläuft: tests/test_uhrwerk.py
    js = (Path(windows.__file__).parent.parent / "web" / "modell.js").read_text(encoding="utf-8")
    assert "if (message.an === false && !message.nur) stop();" in js and f"TURN_MS = {motion.TURN_S * 1000:g}" in js


@pytest.mark.parametrize("satz", ["Stopp, vergiss es", "Stopp, ich mach das selber", "Stopp, lass das", "Stopp, das reicht", "Stopp, hör auf jetzt", "Stopp das Interview"])
def test_nach_stopp_ist_ruhe(bau, satz):  # noqa: F811
    """Ab drei Wörtern galt der Satz nach dem Anhalten als neuer Auftrag, auch wenn er nichts verlangt."""
    d = bau()
    waehrend(d, satz)
    assert len(d.claude.auftraege) == 1 and not d.voice.said


@pytest.mark.parametrize("satz", ["Stopp, falsche Sitzung", "Stopp, nimm die andere", "Halt, nicht dort", "Okay stopp, das ist der falsche Chat", "Stopp, mach selber", "Stopp, vergiss es, nimm lieber Word", "Stop, wrong chat"])
def test_nach_stopp_kommt_dran_was_er_dazu_sagt(bau, satz):  # noqa: F811
    d = bau()
    waehrend(d, satz)
    assert len(d.claude.auftraege) == 2 and d.claude.auftraege[1] == satz


def test_hielt_ihn_schon_das_mitgeschriebene_an_kommt_der_satz_nicht_nochmals(bau):  # noqa: F811
    """Bis der ganze Satz erkannt ist, vergeht rund eine Sekunde. Bis dahin war der Auftrag beendet, und "Nein, stopp, vergiss es" ging als neuer an Claude."""
    d = bau()
    d.claude.warte = threading.Event()
    d.take_sentence("Fass die Vorlesung zusammen", True)
    while not d.claude.auftraege:
        time.sleep(0.005)
    d.partial_sentence("Nein, stopp", True, False, 7)
    d.claude.warte.set()
    fertig(d)
    d.take_sentence("Nein, stopp, vergiss es", True, number=7)
    fertig(d)
    assert len(d.claude.auftraege) == 1 and [z["ereignis"] for z in d.log.lines].count("notstopp") == 1


@pytest.mark.parametrize("satz, taste", [("Wie bitte?", True), ("Morph, wie bitte?", False), ("Wie?", True), ("Wie jetzt?", True), ("Wie nochmal?", True)])
def test_wie_bitte_wischt_die_tafel_nicht(modell, satz, taste):
    """Er hat nicht verstanden, was dasteht, und fragt nach: weg war es. "bitte" fällt als Füllwort, und "wie" liegt für difflib nahe genug an "wipe"."""
    d = modell()
    d.take_sentence(satz, taste)
    fertig(d)
    assert [f for _, _, f in d.tools.drawings if f.get("form") == "modell"] and "Weggewischt" not in blasen(d)


@pytest.mark.parametrize("satz, art", [("Zeichnung weiter", "frei"), ("Zeichnungen", "frei"), ("Ausführen", "frei"), ("Teil den Bildschirm", "frei"), ("Share your screen", "frei"), ("Alt", "frei"),
                                       ("Lese vor", "vorlesen"), ("Wische es weg", "wischen"), ("Mach du das weg", "wischen"), ("Hört auf", "stopp"), ("Aufhörn", "stopp"), ("Stoppt", "stopp"), ("Halte an", "stopp")])
def test_ein_hoerfehler_ist_nur_was_wort_fuer_wort_aehnlich_ist(satz, art):
    assert understand(satz).kind == art


@pytest.mark.parametrize("satz", ["Top", "Top!"])
def test_top_haelt_nichts_an(bau, satz):  # noqa: F811
    d = bau()
    waehrend(d, satz)
    assert "Gestoppt" not in blasen(d) and "Erledigt." in d.voice.said


@pytest.mark.kennenlernen
def test_beim_ueben_gilt_auch_nein_stopp(los):  # noqa: F811
    """Mit ausgeschalteter Stimme zählt er nur in der Blase."""
    d = bis(los(), "anhalten")
    d.voice.is_on = False
    d.warte(3)
    d.take_sentence("Nein, stopp", True)
    fertig(d)
    d.warte(1)
    assert not d.claude.auftraege and d.introduction.phase != "zaehlt"


# -- 3. Das Mikrofon mit der Maus aus, und mit der Stimme wieder an ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Mach das Mikrofon wieder an", "Mikrofon wieder an", "Mikro an", "Schalt das Mikrofon wieder an", "Hör mir wieder zu", "Du kannst wieder zuhören", "Turn the microphone on"])
def test_mit_der_taste_laesst_sich_das_mikrofon_wieder_einschalten(bau, satz):  # noqa: F811
    """Der Satz ging an Claude: 15 Sekunden, Windows-Einstellungen auf, und es war immer noch aus."""
    d = bau()
    for aus in (lambda: d.controls._microphone({}), lambda: (d.take_sentence("Mikrofon aus", True), d.brain.history.append((time.monotonic(), "Wie spät ist es?", "Drei Uhr.")))):  # mit der Maus, und mit der Stimme gleich nach einem Auftrag
        aus()
        assert not d.ear.listening.is_set()
        d.take_sentence(satz, True)
        fertig(d)
        assert d.ear.listening.is_set() and not d.figure.asleep and not d.claude.auftraege


def test_hoert_er_schon_zu_ist_das_mikrofon_von_discord_gemeint(bau):  # noqa: F811
    d = bau()
    d.take_sentence("Mach das Mikrofon wieder an", True)
    fertig(d)
    d.controls._microphone({})
    d.take_sentence("Schalt das Mikrofon in Discord wieder an", True)
    fertig(d)
    assert len(d.claude.auftraege) == 2 and not d.ear.listening.is_set()  # was er sonst noch sagt, schaltet es nicht ein


def test_hoerst_du_mich_mit_ausgeschaltetem_mikrofon(bau):  # noqa: F811
    d = bau()
    d.controls._microphone({})
    d.take_sentence("Hörst du mich?", True)
    assert "nur noch, wenn Sie die rechte Umschalttaste halten" in d.voice.said[-1]


@pytest.mark.parametrize("womit", ["maus", "stimme"])
def test_nach_einem_spiel_im_vollbild_bleibt_es_aus(bau, monkeypatch, womit):  # noqa: F811
    """Danach hörte es wieder mit, ohne ein Wort dazu, und die Figur schlief dabei weiter."""
    from program_parts import replace_in_main
    d, spiel, uhr = bau(), iter([True, False]), [100.0]
    if womit == "maus":
        d.controls._microphone({})
    else:
        d.take_sentence("Mikrofon aus", True)
        fertig(d)
    assert not d.ear.listening.is_set()

    def vollbild():
        if (s := next(spiel, None)) is None:
            raise KeyboardInterrupt
        return s
    replace_in_main(monkeypatch, "time", type("Zeit", (), {"monotonic": staticmethod(lambda: uhr[0]), "sleep": staticmethod(lambda s: uhr.__setitem__(0, uhr[0] + 1))}))
    d.windows = type("W", (), {"is_pressed": staticmethod(lambda n: False), "was_pressed": staticmethod(lambda n: False), "full_screen_game": staticmethod(vollbild)})
    d.mouse_path = type("M", (), {"take_finished": lambda s: [], "pressed": False, "switch_on": lambda s: None, "switch_off": lambda s: None})()
    d.hand = type("H", (), {"look": lambda s: None})()
    for name in ("_check_key_held_long", "_check_edge", "_check_mode", "check_duration", "_check_microphone"):
        setattr(d, name, lambda *a: None)
    with pytest.raises(KeyboardInterrupt):
        d._watch_keys()
    assert d.figure.asleep and not d.ear.listening.is_set()


# -- 4. Kennenlernen: so antwortet man wirklich -----------------------------------------------------------------------------------------------------------
@pytest.mark.kennenlernen
@pytest.mark.parametrize("taste", [True, False])
@pytest.mark.parametrize("satz", ["Jo", "Ja, machen wir", "Okay, los", "Ich bin bereit", "Hallo", "Öffne den Rechner"])
def test_auf_den_gruss_gilt_jeder_satz(los, satz, taste):  # noqa: F811
    """Ohne Taste geschah nichts. Mit Taste fragte Claude "worauf bezieht sich das Ja?" (echtes Opus 5.6), und er begrüsste nochmals von vorn."""
    d = los()
    d.warte(1)  # erst dann hört er ohne Taste zu
    d.take_sentence(satz, taste)
    fertig(d)
    d.warte(3)
    assert schritt(d) == ("name" if taste else "hallo") and not d.claude.auftraege and ("Gehört habe ich das auch so" in d.voice.said[-1]) is not taste


@pytest.mark.kennenlernen
@pytest.mark.parametrize("satz", ["Ja", "Okay", "Gut", "Super", "Das ist gut", "Dunkel ist gut"])
def test_auf_so_gilt_ein_ja(los, satz):  # noqa: F811
    """"So? Dann «Weiter», oder ..." Darauf sagt man "Ja"."""
    d = bis(los(), "aussehen")
    d.take_sentence("Dunkel", True)
    d.take_sentence(satz, True)
    fertig(d)
    assert schritt(d) == "auftrag" and not d.claude.auftraege


@pytest.mark.kennenlernen
@pytest.mark.parametrize("satz, du", [("Hallo, ich bin Alex", False), ("Du kannst mich Alex nennen", False), ("Alex, und du?", True), ("Alex, wir können Du sagen", True)])
def test_er_stellt_sich_vor(los, satz, du):  # noqa: F811
    d = bis(los(), "anrede")
    d.take_sentence(satz, True)
    fertig(d)
    assert naming.user_name(d.config.values) == "Alex" and naming.says_du(d.config.values) is du and not d.claude.auftraege


@pytest.mark.kennenlernen
@pytest.mark.parametrize("satz, name", [("Nova bitte", "Nova"), ("Langweilig", "Morph"), ("Derselbe", "Morph"), ("Normal", "Morph"), ("Standard", "Morph")])
def test_nicht_jedes_wort_ist_ein_name(los, satz, name):  # noqa: F811
    """"Nova bitte" lehnte er ab ("Ein einziges Wort bitte. Besser gehen Nova ..."), und wer "Langweilig" sagte, hatte danach einen Helfer namens Langweilig."""
    d = bis(los(), "name")
    d.take_sentence(satz, True)
    fertig(d)
    assert d.wake_name() == name


@pytest.mark.kennenlernen
def test_nochmal_ist_nicht_sein_erster_auftrag(los):  # noqa: F811
    d = bis(los(), "auftrag")
    d.take_sentence("Wie bitte?", True)
    fertig(d)
    d.warte(3)
    assert schritt(d) == "auftrag" and not d.claude.auftraege


@pytest.mark.kennenlernen
@pytest.mark.parametrize("satz", ["Später", "Alles überspringen", "Kein Bock", "Nein, später", "Ich kenne dich schon"])
def test_gleich_am_anfang_ist_auch_das_ganze_zu_ueberspringen(los, satz):  # noqa: F811
    """Sie gingen als Auftrag an Claude."""
    d = los()
    d.take_sentence(satz, True)
    fertig(d)
    d.warte(3)
    assert schritt(d) == "" and not d.claude.auftraege


# -- 5. Sätze, die in 0.9.0 an Claude gingen und jetzt etwas anderes tun ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Zeig mir die Einführung", "Öffne die Einführung", "Starte das Setup", "Öffne das Setup", "Mach das Setup", "Stell dich vor", "Introduce yourself"])
def test_das_meint_nicht_das_kennenlernen(satz):
    """Die Einführung im Skript, das Setup, das er eben heruntergeladen hat, und "Stell dich vor" vor einem Freund: Alles begann die acht Schritte von vorn."""
    assert understand(satz).kind == "frei"


@pytest.mark.parametrize("satz", ["Richte dich neu ein", "Kannst du dich neu einrichten?", "Stell dich nochmals vor", "Zeig mir deine Einführung", "Lass uns das Kennenlernen machen", "Set yourself up again"])
def test_das_meint_das_kennenlernen(satz):
    assert understand(satz).kind == "einrichtung"


def selber(bau):  # noqa: F811
    d = bau()
    d.warm_up = lambda: None
    return d


@pytest.mark.parametrize("satz, wert", [("Kannst du mich duzen?", {"anrede": "du"}), ("Können wir uns duzen?", {"anrede": "du"}), ("Kannst du mich Alex nennen?", {"name": "Alex"})])
def test_gefragt_heisst_getan(bau, satz, wert):  # noqa: F811
    """Er sagte drei Sätze vor ("Nenn dich Nova", "Nenn mich Alex", "Sag du zu mir") und blieb beim Sie."""
    d = selber(bau)
    assert understand("Can I call you back?").kind == understand("Kann ich dich so nennen?").kind == "frei"
    d.take_sentence(satz, True)
    assert wert.items() <= d.config.values["nutzer"].items() and not any("«" in t for t in d.voice.said) and not d.claude.auftraege


@pytest.mark.parametrize("satz", ["Kann ich dir einen anderen Namen geben?", "Kann ich dich umbenennen?", "Kannst du anders heissen?"])
def test_umbenennen_fragt_nur_nach_dem_namen(bau, satz):  # noqa: F811
    for antworten, heisst in (("Nova bitte",), "Nova"), (("Vielleicht Langweilig?", "Nein"), "Morph"), (("Nein",), "Morph"), (("Bleib bei Morph",), "Morph"), (("Ja", "Atlas"), "Atlas"):
        d = selber(bau)
        d.take_sentence(satz, True)
        assert d.voice.said == ["Gern. Wie soll ich heissen?"]
        for a in antworten:
            d.take_sentence(a, True)
            fertig(d)
        assert d.wake_name() == heisst and not d.claude.auftraege, antworten


def test_ohne_taste_wird_nicht_jedes_wort_im_zimmer_sein_name(bau):  # noqa: F811
    d = selber(bau)
    d.take_sentence("Kann ich dich umbenennen?", True)
    d.everyday.voice_done()
    d.take_sentence("Kaffee", False)
    assert d.wake_name() == "Morph"
    d.take_sentence("Nova", False)
    assert d.wake_name() == "Nova"


def test_einstellungen_und_eingabefeld_gehen_auf(bau, monkeypatch):  # noqa: F811
    """Claude zeichnete eine Tabelle mit Sätzen zum Auswendiglernen und erklärte, wo man zum Tippen klickt."""
    d, auf = bau(), []
    monkeypatch.setattr(d.controls, "_settings", auf.append)
    d.take_sentence("Zeig mir mal deine Einstellungen", True)
    d.take_sentence("Ich kann gerade nicht reden, ich möchte dir lieber tippen", True)
    assert auf == [{}] and {"art": "tippen"} in d.stage.post and not d.claude.auftraege
    for satz in ("Zeig mir die Einstellungen", "Lass mich das tippen", "Ich möchte eine Mail schreiben"):  # die von Windows, und was er selbst tun will
        assert understand(satz).kind == "frei"


# -- 6. "Frag nicht so viel" ----------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Frag nicht so viel", "Frag nicht immer so viel"])
def test_frag_nicht_so_viel_verwirft_keine_karte(satz):
    """Jedes "so" fiel als Füllwort weg, auch das in "so viel": Der Satz galt als Nein und als Wunsch zum Entwurf. Seit dem 23.12.2026 ist er ein Ja zu dieser Karte (test_karten_wichtig.py)."""
    ja, _, _, _, f = tj.lauf([(0.1, satz, True)], warten=0.6)
    assert do_it_yourself(satz) == "ja" and f.wish == "" and ja is True


@pytest.mark.parametrize("satz", ["Hör auf zu fragen", "Frag nicht immer"])
def test_mitten_in_der_arbeit_haelt_er_darauf_keinen_vortrag(bau, satz):  # noqa: F811
    """Die Weiche machte die Frage "Warum fragst du?" daraus: über 350 Zeichen laut in den laufenden Auftrag hinein, und geändert hat sich nichts."""
    d, frei = bau(), []
    d.tools.set_free_hand = lambda an, *brief: frei.append(an)
    mitten = waehrend(d, satz)
    assert do_it_yourself(satz) == "ja" and mitten == [] and True in frei
    d = bau()  # in Ruhe genügt ein Satz
    d.take_sentence(satz, True)
    assert len(d.voice.said) == 1 and len(d.voice.said[0]) < 120 and "nur noch bei Wichtigem" in d.voice.said[0]  # und bietet an, was er wohl will


@pytest.mark.parametrize("satz, gilt", [("Ja ja, mach schon", True), ("Ja schick endlich", True), ("Schick endlich ab", True), ("Ja, Morph", True), ("Das machst du", False), ("Passt scho", False), ("Ich hab doch Ja gesagt", False), ("Los jetzt", False)])
def test_ein_ungeduldiges_ja_verwirft_den_entwurf_nicht(bau, satz, gilt):  # noqa: F811
    """Er wurde verworfen und als Änderungswunsch an Claude geschickt: Danach kam dieselbe Karte nochmals. Was kein klares Ja ist, bleibt keines; er fragt dann "Soll ich?"."""
    d, ergebnis = bau(), []
    faden = threading.Thread(target=lambda: ergebnis.append(d.approval_card.ask("Abschicken", "WhatsApp.exe · Mama", "Hoi", easy=True)))
    faden.start()
    while not d.approval_card.open or d.approval_card.since < 0:
        time.sleep(0.005)
    time.sleep(0.05)
    d.take_sentence(satz, True)
    faden.join(5)
    assert ergebnis == [gilt] and (gilt or d.approval_card.reason == "zeit" and any("Soll ich" in t for t in d.voice.said[1:]))


@pytest.mark.parametrize("satz", ["Ja, aber mach schon Dienstag daraus", "Schick endlich an Tom", "Schon gut", "Doch nicht"])
def test_wer_etwas_anderes_will_bekommt_kein_ja(satz):
    ja, _, _, _, f = tj.lauf([(0.1, satz, True)], warten=0.6)
    assert ja is False and f.reason == "nein"


# -- 7. Interview und Name ------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Ich muss kurz überlegen", "Ich muss schnell überlegen", "Lass mich schnell überlegen", "Wart mal", "Wart schnell", "Ich überleg kurz", "Gib mir eine Sekunde", "Ja, also"])
def test_er_sagt_dass_er_ueberlegt(satz):
    """Es galt nach 1.6 s als Antwort, und Claude redete ihm in die Pause hinein (echtes Opus 5.6: "Lassen Sie sich ruhig Zeit. Nochmals die Zahlen ...")."""
    assert practice_talk.is_thinking(satz)


@pytest.mark.parametrize("satz", ["Ja", "Ich muss oft überlegen, was ich sage", "Ich denke nach dem Studium an eine Bank", "Warten kann ich gut", "Also ich mag Zahlen"])
def test_das_ist_schon_eine_antwort(satz):
    assert not practice_talk.is_thinking(satz)


def test_wie_bitte_mit_der_taste_wiederholt_die_frage(bau, monkeypatch):  # noqa: F811
    """Mit Taste hiess "Wie bitte?" wischen (oben), der Satz ging also am Gespräch vorbei und blieb liegen."""
    from test_interview import bis as warte_bis
    from test_interview import fragt
    d = bau()
    d.ear.spoken_over, d.ear.recognising_key, d.ear.talking, d.ear.running_sentence, d.ear.began_at = [], threading.Event(), lambda: False, lambda without_own=False: None, {}
    g = d.tools.conversation
    g.talking = d._still_answering
    d.claude.antworten = [fragt("Was reizt Sie daran?")]
    d.take_sentence("Spiel den Interviewer für mein Gespräch bei der Bank", True)
    warte_bis(lambda: g.is_waiting)
    d.take_sentence("Wie bitte?", True)
    time.sleep(0.4)
    gesagt = list(d.voice.said)
    d.emergency_stop()
    fertig(d)
    assert gesagt == ["Was reizt Sie daran?"] * 2


@pytest.mark.parametrize("satz", ["Du Morph, was steht da?", "Du, Morph, mach mal Musik an", "Ja Morph, mach das", "Und Morph, wie spät ist es?", "Also Morph, öffne Discord"])
def test_so_ruft_man_ihn(satz):
    assert without_wake_word(satz, ["morph"]) is not None


def test_wer_ueber_ihn_redet_ruft_ihn_nicht():
    for satz in ("Und Morph hat das gestern gemacht", "Also Morph kann auch Musik", "Ja Morph ist nett", "Du Morph ist komisch"):
        assert without_wake_word(satz, ["morph"]) is None, satz
    assert without_wake_word("Ja, Morph", ["morph"]) == "ja" and not understanding.is_yes_with_name("ja")  # an einer Karte braucht es dafür weiter die Taste
