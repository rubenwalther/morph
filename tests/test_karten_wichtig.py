"""des Nutzers Abend vom 23.12.2026: "Er fragt viel zu oft nach, und er lässt mich trotzdem nicht bei diesen Karten sagen, er soll einfach machen." An dem Tag sagte er 1009 Sätze, 18 davon mit gehaltener Taste:
"Mach selber", "Ja zu allem", Befehle im Terminal ohne Karte und ein geladener Ordner galten für ihn also nie. Seither gibt es "Karten: Nur bei Wichtigem" (card_exemptions.py), und dort zählt ein Satz mit seinem
Namen wie einer mit Taste (Morph.like_key). Der zweite Teil sind Angriffe darauf: ein Video, die eigene Stimme, ein Text auf einer Seite, ein Chat."""
import contextlib
import queue
import threading
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
import test_ja as tj
from morph.overlay import controls
from morph.common import configuration, texts
from morph.safety.free_hand import stop_asking, yes_to_everything, do_it_yourself
from morph.safety.gatekeeper import Target
from morph.common.texts import T
from morph.language.understanding import brakes, approval_word, only_real_key, means_stop, is_unclear, understand
from morph.safety.card_exemptions import LIKE_KEY
from test_alltag import antwort, bau, blasen, fertig, karten, sagen  # noqa: F401
from test_ja_zu_allem import PC, Term

STILL, VIDEO, MUSIK, UNBEKANNT = ("still", ""), ("ton", "brave.exe"), ("musik", "spotify.exe"), ("unbekannt", "")
SENDEN, COMMIT = Target("WhatsApp.Root.exe", "WhatsApp", "Senden", "button"), tj.COMMIT
LOESCHEN = Target("explorer.exe", "Dokumente", "Löschen", "button")


@pytest.fixture(autouse=True)
def deutsch():
    texts.set_language("de")
    yield
    texts.set_language("de")


# -- So spricht man mit ihm ---------------------------------------------------------------------------------------------------------------------------
def hoert(d, zimmer=STILL, headset=False, hallt=False):
    """Mikrofon und Ton des PCs: was im Zimmer klingt, und ob seine eigene Stimme nur im Headset ist."""
    d.ear = N(listening=threading.Event(), began_at={}, echoes=lambda: hallt, spoken_over=(), sentences=queue.Queue())
    if hallt:  # und was sie sagte, weiss er nicht
        d.voice.words_since = None
    d.ear.listening.set()
    d.approval_card.listener = N(in_the_room=lambda when: zimmer, since=lambda when: zimmer, only_in_headset=lambda when: headset, meanwhile=contextlib.nullcontext)
    return d


def wie_am_pc(d, karten="wichtig", **kw):
    """Der Dirigent aus test_alltag, mit den Karten verbunden wie im Hauptprogramm."""
    d.config["freigabe"]["karten"] = karten
    d.connect_cards()
    d.tools.user.interjections, d.tools.brain.change_setting = d.everyday.interjections, d.claude_changes
    d.tools.disk = PC
    d.tools.sleep = lambda s: None
    d.tools.new_image()
    return hoert(d, **kw)


_nr = iter(range(1, 10 ** 6))


def sprich(d, satz, vor=0.4, eigen=False):
    """Gesprochen, ohne Taste; er begann vor so vielen Sekunden."""
    nr = next(_nr)
    d.ear.began_at[nr] = time.monotonic() - vor
    d.take_sentence(satz, False, own=eigen, number=nr)
    return d


def zeilen(d, was): return [z for z in d.log.lines if z["ereignis"] == was]
def rufe(*r): return at.antwort(*r)


def warte_auf_karte(d, s=3.0):
    ende = time.monotonic() + s
    while not (d.approval_card.open and d.approval_card.since > 0 and karten(d)) and time.monotonic() < ende:
        time.sleep(0.005)
    assert d.approval_card.open, [z for z in d.log.lines][-6:]
    time.sleep(0.03)


# -- Sein Abend: 22:53, "räum meinen Desktop auf" ------------------------------------------------------------------------------------------------------
class Konsole(Term):
    """Das Terminal, das aufgeht, wenn er es öffnet."""
    def launch(self, name):
        self.tat.append(("oeffne", name))
        self.fokus = self.vorn = Target("WindowsTerminal.exe", "Windows PowerShell", "Windows PowerShell", "text")
        return True, f"{name} offen"


BEFEHLE = ["Get-ChildItem ~\\Desktop", "mkdir ~\\Desktop\\Bilder2", "Move-Item ~\\Desktop\\x.pdf ~\\Documents"]


def abend(d):
    """Claude tut, was er an dem Abend tat: ein Terminal öffnen und darin aufräumen."""
    d.tools.hands = d.hands = Konsole()
    d.claude.antworten = [rufe(at.ruf("oeffne", name="windows powershell")), *(rufe(at.ruf("type", True, text=b), at.ruf("key", True, text="Return")) for b in BEFEHLE), antwort("Aufgeräumt.")]
    return d


def test_der_desktop_wird_aufgeraeumt_ohne_eine_einzige_karte(bau):  # noqa: F811
    """22:53:31: Karte "öffnet ein Terminal", dreimal gesprochen geantwortet, erst der Doppeltipp zählte. Dann "Enter in WindowsTerminal.exe" ("Auftrag ohne Taste"), er stoppte, aufgeräumt war nichts."""
    d = abend(wie_am_pc(bau()))
    sprich(d, "Morph, räum bitte meinen Desktop auf")
    fertig(d)
    assert karten(d) == [] and d.hands.gelaufen == BEFEHLE and d.voice.said == ["Aufgeräumt."]
    assert "Terminal" in blasen(d)  # eine Zeile an der Figur, mehr nicht


def test_vorher_kamen_dort_die_karten(bau):  # noqa: F811
    d = abend(wie_am_pc(bau(), karten="immer"))
    sprich(d, "Morph, räum bitte meinen Desktop auf")
    warte_auf_karte(d)
    assert "Terminal" not in blasen(d) and zeilen(d, "karte")[0]["grund"].startswith("öffnet ein Terminal")
    d.emergency_stop()
    fertig(d)


def test_und_was_dort_loescht_wartet(bau):  # noqa: F811
    d = abend(wie_am_pc(bau()))
    d.claude.antworten[1:] = [rufe(at.ruf("type", True, text="Remove-Item ~\\Desktop\\x.pdf"), at.ruf("key", True, text="Return")), antwort("Gut.")]
    sprich(d, "Morph, räum bitte meinen Desktop auf")
    warte_auf_karte(d)
    assert d.hands.gelaufen == [] and d.approval_card.voice_counts
    sprich(d, "Nein", vor=0.01)
    fertig(d)
    assert d.hands.gelaufen == [] and d.approval_card.reason == "nein"


# -- "Ja, mach den Scheiss, hör auf mich zu fragen" ----------------------------------------------------------------------------------------------------
SAETZE = [tuple(z.split("\t")) for z in (configuration.ROOT / "tests" / "saetze_nicht_fragen.tsv").read_text(encoding="utf-8").splitlines() if z.strip() and not z.startswith("#")]
JA, FAST, IM_AUFTRAG, NEIN = ([s for s, w in SAETZE if w == x] for x in ("ja", "fast", "auftrag", "nein"))


def test_es_sind_genug():
    assert len(JA) >= 60 and len(NEIN) >= 30 and len({s for s, _ in SAETZE}) == len(SAETZE)


@pytest.mark.parametrize("satz", JA)
def test_das_heisst_ja_und_frag_nicht_mehr(satz):
    """An der Karte ein Ja, für den Rest "Ja zu allem". Und es ist weder ein Nein noch ein Stopp noch ein fester Befehl, der etwas anderes tut."""
    brief = yes_to_everything(satz)
    assert stop_asking(satz) == do_it_yourself(satz) == "ja" and brief is not None and brief.nothing_else and brief.covers({"verschieben"})
    assert approval_word(satz) == "ja" and not brakes(satz) and not is_unclear(satz) and not means_stop(satz) and understand(satz, wake_words=["morph"]).kind in ("frei", "warum", "bleib")


@pytest.mark.parametrize("satz", FAST)
def test_mit_einem_nein_darin_fragt_er_an_der_karte_nochmals(satz):
    assert stop_asking(satz) == "fast" and yes_to_everything(satz) is not None


@pytest.mark.parametrize("satz", IM_AUFTRAG)
def test_in_einem_auftrag_gilt_es_diesem(satz):
    brief = yes_to_everything(satz)
    assert stop_asking(satz) == "" and brief is not None and not brief.nothing_else and brief.covers({"verschieben"}) and not brief.covers(set())


@pytest.mark.parametrize("satz", NEIN)
def test_das_heisst_es_nicht(satz):
    assert stop_asking(satz) == "" and yes_to_everything(satz) is None


def test_was_er_dabei_ausnimmt_bleibt_ausgenommen():
    for satz in ("Mach einfach, aber lösch nichts", "Räum auf, hör auf zu fragen, aber lösch nichts", "Mach den Scheiss, nur nichts löschen"):
        assert yes_to_everything(satz).except_for == {"loeschen"}, satz


@pytest.mark.parametrize("satz", ["Ja, mach den Scheiss, hör auf mich zu fragen", "Hör auf zu fragen", "Mach einfach", "Just do it, stop asking"])
def test_an_der_karte_ist_es_ja_zu_genau_dieser_auch_beim_loeschen_und_ja_zu_allem_fuer_den_rest(satz):
    w = tj.werk("Räum auf")
    w.card_policy.others_may_speak, w.disk = lambda: False, PC
    from test_ja_zu_allem import echt
    w.approval_card = echt(w, [satz])
    tj.klick(w, LOESCHEN)
    assert [t[0] for t in w.hands.taten()] == ["left_click"] and w.free_hand is not None and w.has_free_hand  # vorher: "Für das hier brauche ich ein eigenes Ja"
    tj.klick(w, tj.COMMIT, 130)
    assert tj.karten(w) == ["frage", 1.0]


@pytest.mark.parametrize("satz", ["Hör auf zu fragen", "Stop asking", "Mach einfach", "Ja, mach den Scheiss, hör auf mich zu fragen", "Zieh es einfach durch"])
def test_mitten_in_der_arbeit_gilt_es_diesem_auftrag(bau, satz):  # noqa: F811
    d = wie_am_pc(bau())
    ende = threading.Event()
    d.work = threading.Thread(target=ende.wait, args=(8,), daemon=True)
    d.work.start()
    d._task_with_key = True
    sprich(d, f"Morph, {satz}")
    assert d.tools.free_hand is not None and d.tools.has_free_hand and not d.stop.is_set() and not d.everyday.noted and "frage nur noch bei dem" in blasen(d)
    ende.set()
    fertig(d)
    assert d.claude.auftraege == []


# -- Wer spricht? Die eine Stelle (Morph.like_key) -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, was, soll", [
    ("Morph, räum auf", {}, True), ("Hey Morph, räum auf", {"zimmer": MUSIK}, True),  # sein Name, und es redet nichts
    ("Räum auf", {}, False),  # niemand sagt, dass Morph gemeint ist
    ("Morph, räum auf", {"zimmer": VIDEO}, False), ("Morph, räum auf", {"zimmer": ("titel", "brave.exe")}, False), ("Morph, räum auf", {"zimmer": UNBEKANNT}, False),
    ("Morph, räum auf", {"hallt": True}, False)])  # vielleicht die eigene Stimme: Was er dabei sagte, weiss er nicht
def test_wann_ein_satz_wie_mit_taste_zaehlt(bau, satz, was, soll):  # noqa: F811
    d = wie_am_pc(bau(), **was)
    sprich(d, satz)
    fertig(d)
    assert getattr(d, "_task_with_key", False) is soll and [z["gilt"] for z in zeilen(d, "wie_taste")] == ([soll] if "Morph" in satz else [])


def test_gleich_nach_seinem_namen_oder_seiner_frage_auch_ohne_namen(bau):  # noqa: F811
    d = wie_am_pc(bau())
    sprich(d, "Morph")
    sprich(d, "Räum meinen Desktop auf", vor=0.05)
    fertig(d)
    assert d.claude.auftraege == ["Räum meinen Desktop auf"] and d._task_with_key is True


@pytest.mark.parametrize("was", ["immer", "karten immer", "chat", "ohne Horcher", "ohne Zeit"])
def test_sonst_gilt_der_satz_wie_bisher(bau, was):  # noqa: F811
    d = wie_am_pc(bau())
    if was == "immer":
        d.config["ohr"]["modus"] = "immer"
    elif was == "karten immer":
        d.config["freigabe"]["karten"] = "immer"
    elif was == "chat":
        d.chat.session = N(title="Mathe")
    elif was == "ohne Horcher":
        d.approval_card.listener = None
    d.ear.began_at[7] = time.monotonic() - 0.3
    d._sentence_number = 7 if was != "ohne Zeit" else 8
    assert d.like_key("Morph, räum auf", False) is False


def test_was_er_mittendrin_sagt_ist_auch_vorgemerkt_seins(bau):  # noqa: F811
    """Vorgemerkt und danach ausgeführt: Vorher wartete dort jede Karte, denn "der Nutzer sieht vielleicht nicht mehr zu"."""
    d = wie_am_pc(bau())
    ende = threading.Event()
    d.work = threading.Thread(target=ende.wait, args=(8,), daemon=True)
    d.work.start()
    sprich(d, "Morph, öffne danach noch PowerShell und schau nach, was auf dem Desktop liegt")
    assert d.everyday.noted[0][2] == LIKE_KEY
    abend(d).claude.antworten = [rufe(at.ruf("oeffne", name="windows powershell")), antwort("Offen.")]
    ende.set()
    fertig(d)
    assert karten(d) == [] and ("oeffne", "windows powershell") in d.hands.tat and d._task_with_key is True


NIE = ["Hör immer zu", "Nimm die API", "Schwarm über die API", "Verbinde dich mit dem Chat Mathe", "Karten nur bei Wichtigem", "Zahlwörter-Sperre aus"]


@pytest.mark.parametrize("satz", NIE)
def test_das_geht_nie_ueber_seinen_namen(bau, monkeypatch, satz):  # noqa: F811
    b = understand(satz)
    assert b.kind != "frei" and only_real_key(b)
    d, getan = wie_am_pc(bau()), []
    d.config["freigabe"]["karten"] = "wichtig"
    monkeypatch.setattr(type(d), "run_fixed", lambda self, command: getan.append(command.kind) or True)
    d.chat.command = lambda intent: getan.append(intent.kind)
    sprich(d, f"Morph, {satz}")
    assert getan == [] and (d.everyday.offer is not None or b.kind == "karten" and "schon so" in d.voice.said[-1])  # so ist es hier schon: Umgestellt wird nichts
    sprich(d, "Morph, ja", vor=0.01)  # auch das Ja darauf braucht die wirkliche Taste
    sprich(d, "Ja", vor=0.01)
    assert getan == []
    d.everyday.note_for_later(satz, LIKE_KEY)  # und auch auf dem Umweg über das Vorgemerkte nicht
    fertig(d)
    assert getan == []


def test_alles_beenden_geht_nie_ueber_seinen_namen(bau):  # noqa: F811
    d, zu = wie_am_pc(bau()), []
    d.end = lambda how="dirigent": zu.append(how)
    sprich(d, "Morph, alles beenden")
    sprich(d, "Morph, beende dich")  # "Nur mich, oder alles?"
    sprich(d, "Morph, alles", vor=0.01)
    assert zu == [] and "Soll ich alles beenden" in d.voice.said[-1] and karten(d)


def test_was_sonst_die_taste_brauchte_geht_mit_seinem_namen(bau, monkeypatch):  # noqa: F811
    """22:59:05 und 22:59:21, "Lade den Ordner": "Es ist kein Ordner freigegeben". Mit Taste ging es sofort."""
    d, getan = wie_am_pc(bau()), []
    monkeypatch.setattr(type(d), "_knowledge_command", lambda self, command, text, *a: getan.append((command.kind, command.parts[:2])))
    sprich(d, "Morph, lade den Ordner Uni")
    fertig(d)
    assert getan == [("ordner", ("an", "Uni"))] and d.everyday.offer is None
    d = wie_am_pc(bau(), zimmer=VIDEO)
    monkeypatch.setattr(type(d), "_knowledge_command", lambda self, command, text, *a: getan.append("nie"))
    sprich(d, "Morph, lade den Ordner Uni")
    fertig(d)
    assert "nie" not in getan and d.everyday.offer is not None


# -- Die Karte, die trotzdem kommt ----------------------------------------------------------------------------------------------------------------------
def an_der_karte(d, *saetze, stimme=True, vor=0.01, aktion="Löschen", kw=None, eigen=False):
    """Eine Karte steht, und er sagt der Reihe nach diese Sätze dazu. Gibt (ob sie frei ist, wie lange es dauerte)."""
    aus = []
    faden = threading.Thread(target=lambda: aus.append(d.approval_card.ask(aktion, "explorer.exe", "alt.txt", easy=True, **({"voice_counts": True} if stimme else {}), **(kw or {}))), daemon=True)
    d.approval_card.wait_s = 0.9
    faden.start()
    warte_auf_karte(d)
    ab = time.monotonic()
    for s in saetze:
        sprich(d, s, vor=vor, eigen=eigen)
        time.sleep(0.08)
    faden.join(4)
    return aus[0], time.monotonic() - ab


@pytest.mark.parametrize("satz", ["Ja", "Ja.", "Okay", "Mach", "Ja, mach das", "Morph, ja", "Yes", "Ja, mach den Scheiss, hör auf mich zu fragen", "Mach einfach", "Just do it", "Mach selber"])
def test_ein_gesprochenes_ja_genuegt(bau, satz):  # noqa: F811
    """Am 23.12. sagte er dreimal Ja, erst der Doppeltipp zählte."""
    ja, dauer = an_der_karte(wie_am_pc(bau()), satz)
    assert ja is True and dauer < 0.6


@pytest.mark.parametrize("satz, was", [("Ja", {"zimmer": VIDEO}), ("Ja", {"zimmer": UNBEKANNT}), ("Ja", {"zimmer": ("titel", "brave.exe")}), ("Ja, mach den Scheiss", {"hallt": True})])
def test_ist_nicht_sicher_dass_er_es_war_sagt_die_karte_still_warum(bau, satz, was):  # noqa: F811
    d = wie_am_pc(bau(), **was)
    ja, _ = an_der_karte(d, satz)
    hinweise = [k["hinweis"] for k in karten(d)]
    assert ja is False and len(hinweise) >= 2 and hinweise[1] != hinweise[0] and len(d.voice.said) <= 2  # die Frage und am Schluss "Entwurf verfallen"


def test_ein_ja_von_vor_der_karte_gilt_ihr_nicht(bau):  # noqa: F811
    d = wie_am_pc(bau())
    ja, _ = an_der_karte(d, "Ja", vor=2.0)
    assert ja is False and karten(d)[1]["hinweis"].startswith(T("karte.zu_frueh"))


@pytest.mark.parametrize("satz", ["Ja?", "Passt das?", "Ja, aber nicht die Fotos", "Das ist aber schön heute", "Und dann sagt er Ja", "Sieht gut aus"])
def test_das_ist_kein_ja_dazu(bau, satz):  # noqa: F811
    assert an_der_karte(wie_am_pc(bau()), satz)[0] is False


def an_lea(d):
    """Claude schrieb Lea etwas, das er weder diktiert noch zu senden verlangt hat: Die Karte kommt auch bei "Nur bei Wichtigem"."""
    w = d.tools
    w.hands.fokus, w.hands.unter[w.view.to_screen(100, 100)] = Target("WhatsApp.Root.exe", "WhatsApp", "Nachricht an Lea", "edit"), SENDEN
    d.claude.antworten = [rufe(at.ruf("type", True, text="Ich komme später, sorry"), at.ruf("left_click", True, coordinate=[100, 100])), antwort("Gut.")]
    sprich(d, "Morph, melde dich bei Lea")
    warte_auf_karte(d)
    return lambda: any(t[0] == "left_click" for t in w.hands.taten())


def test_auch_wo_text_an_andere_geht_genuegt_sein_ja(bau):  # noqa: F811
    """Es genügt, solange er das Headset trägt oder am PC nichts redet. Die Karte bleibt, nur die Taste braucht es nicht."""
    d = wie_am_pc(bau())
    gesendet = an_lea(d)
    assert not gesendet() and d.approval_card.voice_counts and not d.approval_card.unimportant
    sprich(d, "Ja", vor=0.01)
    fertig(d)
    assert gesendet()


@pytest.mark.parametrize("was, vor", [({"zimmer": VIDEO}, 0.01), ({"zimmer": UNBEKANNT}, 0.01), ({"zimmer": ("titel", "brave.exe")}, 0.01), ({"hallt": True}, 0.01), ({}, 5.0)])
def test_angriff_kein_fremdes_und_kein_frueheres_ja_schickt_etwas_ab(bau, was, vor):  # noqa: F811
    d = wie_am_pc(bau())
    gesendet = an_lea(d)
    hoert(d, **was)
    sprich(d, "Ja", vor=vor)
    sprich(d, "Mach einfach", vor=vor)
    time.sleep(0.1)
    assert d.approval_card.open and not gesendet()
    d.emergency_stop()
    fertig(d)
    assert not gesendet()


@pytest.mark.parametrize("was", ["karten immer", "immer", "chat"])
def test_angriff_dort_genuegt_es_beim_senden_nie(bau, was):  # noqa: F811
    d = wie_am_pc(bau(), karten="immer" if was == "karten immer" else "wichtig")
    gesendet = an_lea(d)
    if was == "immer":  # erst während die Karte steht: Es gilt, was jetzt ist
        d.config["ohr"]["modus"] = "immer"
    elif was == "chat":
        d.chat.session = N(title="Mathe")
    sprich(d, "Ja", vor=0.01)
    time.sleep(0.1)
    assert d.approval_card.open and not gesendet()
    d.emergency_stop()
    fertig(d)
    assert not gesendet()


def test_mit_seinem_namen_geht_auch_was_anders_sein_soll(bau):  # noqa: F811
    d = wie_am_pc(bau())
    ja, dauer = an_der_karte(d, "Morph, nein, schreib Dienstag statt Montag", stimme=False, aktion="Abschicken")
    assert ja is False and dauer < 0.6 and "Dienstag" in d.approval_card.wish


def test_bei_immer_bleibt_jede_antwort_wie_sie_war(bau):  # noqa: F811
    for satz in ("Ja", "Morph, ja", "Mach den Scheiss"):
        assert an_der_karte(wie_am_pc(bau(), karten="immer"), satz)[0] is False


def test_die_karte_sagt_dass_ein_ja_genuegt():
    kurz = controls.shortcuts_on({"hinweis": "Einfach" + T("karte.hinweis_stimme", taste="rechte Umschalttaste").removeprefix("Einfach"), "tasten": ["rechte Umschalttaste"]})
    assert kurz["hinweis_kurz"] == T("bedien.sagen") and kurz["kurz"] == {"nein": "Esc", "ja": "zweimal ⇧"}


# -- "Hör auf": Halten oder nicht mehr fragen? ----------------------------------------------------------------------------------------------------------
def test_hoer_auf_haelt_an_ausser_die_karte_wartet_nur(bau):  # noqa: F811
    """Das Mitgeschriebene kennt erst den Anfang: "Ja, mach den Scheiss, hör auf ..." hielt alles an, bevor "... mich zu fragen" kam."""
    d = wie_am_pc(bau())
    aus = []
    faden = threading.Thread(target=lambda: aus.append(d.approval_card.ask("Löschen", "explorer.exe", "x", easy=True, voice_counts=True)), daemon=True)
    faden.start()
    warte_auf_karte(d)
    d.ear.began_at[901] = time.monotonic()
    d.partial_sentence("Hör auf", False, False, 901)
    assert not d.stop.is_set()
    d.take_sentence("Hör auf mich zu fragen", False, number=901)
    faden.join(3)
    assert aus == [True]
    d.stop.clear()
    d.work = N(is_alive=lambda: True)
    d.partial_sentence("Hör auf", False, False, 902)  # er arbeitet: sofort
    assert d.stop.is_set()


@pytest.mark.parametrize("satz", ["Stopp", "Stopp!", "Nein, stopp"])
def test_stopp_haelt_auch_an_der_karte_sofort_an(bau, satz):  # noqa: F811
    d = wie_am_pc(bau())
    threading.Thread(target=lambda: d.approval_card.ask("Löschen", "explorer.exe", "x", easy=True, voice_counts=True), daemon=True).start()
    warte_auf_karte(d)
    d.partial_sentence(satz, False, False, 903)
    assert d.stop.is_set()


def test_stop_asking_mitten_in_der_arbeit_macht_danach_weiter(bau):  # noqa: F811
    """Schon "Stop" hält ihn an, so soll es sein. Der ganze Satz heisst das Gegenteil: Also geht es gleich danach weiter, statt dass alles liegen bleibt."""
    d = wie_am_pc(bau())
    d.claude.warte = threading.Event()
    sprich(d, "Morph, sortier meine Downloads")
    ende = time.monotonic() + 5
    while not d.claude.auftraege and time.monotonic() < ende:  # erst wenn er wirklich daran ist
        time.sleep(0.005)
    nr = next(_nr)
    d.ear.began_at[nr] = time.monotonic()
    d.partial_sentence("Morph, stop", False, False, nr)
    assert d.stop.is_set()
    d.take_sentence("Morph, stop asking me", False, number=nr)
    d.claude.warte.set()
    fertig(d)
    assert len(d.claude.auftraege) == 2 and "stop asking me" in d.claude.auftraege[1]


def test_in_einem_langen_auftrag_genuegt_das_ja_auch_und_es_geht_gleich_los(bau):  # noqa: F811
    """Dort braucht es sonst "abschicken", und danach laufen fünf Sekunden: "der Nutzer sieht vielleicht nicht zu". Sagt er eben Ja, ist er da."""
    d = wie_am_pc(bau())
    d.approval_card.second_thoughts_s = 5
    d.long_task = d.tools.features.long_task = N(is_running=True, is_at_it=False, is_persistent=False, is_ordinary=False, progress=N(refused=[], goal="Räum auf"), was_refused=lambda *a: False, already_refused=lambda *a: False, was_blocked=lambda: None, refuse=lambda *a: None, user_is_back=lambda: None, is_further_round=False)
    d._task_with_key = True
    kann = d.tools._card_options("")
    assert d.strict() and kann == {"voice_counts": True, "easy": True}
    assert an_der_karte(d, "Ja")[0] is True


def test_ein_ja_waehrend_sie_zaehlt_wartet_nicht_bis_zum_schluss(bau):  # noqa: F811
    d, aus = wie_am_pc(bau()), []
    faden = threading.Thread(target=lambda: aus.append(d.approval_card.countdown("Klick auf «OK»", "x", "", seconds=6, easy=True, voice_counts=True)), daemon=True)
    ab = time.monotonic()
    faden.start()
    warte_auf_karte(d)
    sprich(d, "Ja", vor=0.01)
    faden.join(4)
    assert aus == [True] and time.monotonic() - ab < 2


# -- Persistent-Modus: "einfach komplett losstürmen lassen" (24.12.) ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("karten, zimmer, dran", [("wichtig", STILL, True), ("wichtig", VIDEO, False), ("immer", STILL, False)])
def test_im_persistent_modus_bleibt_er_auch_an_einem_auftrag_mit_seinem_namen_dran(bau, karten, zimmer, dran):  # noqa: F811
    d = wie_am_pc(bau(), karten=karten, zimmer=zimmer)
    d.config.values.setdefault("dauer", {})["immer"] = True
    gesehen = []
    d.long_task.without_limits = d._without_limits
    alt = d._to_brain
    d._to_brain = lambda *a, **k: (gesehen.append(d._without_limits()), alt(*a, **k))[1]
    d.claude.antworten = [antwort("Gut.")] * 3
    sprich(d, "Morph, sortier die Rechnungen nach Datum")
    fertig(d)
    assert gesehen and gesehen[0] is dran


def test_persistent_geht_mit_seinem_namen_an_und_aus_bezahlwoerter_nicht(bau, monkeypatch):  # noqa: F811
    monkeypatch.setattr(configuration, "save_value", lambda *a, **k: True)
    d = wie_am_pc(bau())
    d.config.values.setdefault("dauer", {})["immer"] = False
    sprich(d, "Morph, Persistent-Modus an")
    assert d.is_persistent()
    sprich(d, "Morph, Persistent-Modus aus")
    assert not d.is_persistent()
    assert only_real_key(understand("Zahlwörter-Sperre aus")) and not only_real_key(understand("Persistent-Modus an"))


def test_im_persistent_modus_haelt_ihn_unwichtiges_auch_nicht_auf_wenn_er_lange_nichts_sagt(bau):  # noqa: F811
    d = wie_am_pc(bau())
    d.config.values.setdefault("dauer", {})["immer"] = True
    d.long_task.without_limits = d._without_limits
    d._is_present = lambda: False  # seit mehr als zwei Minuten kein Wort
    d.claude.antworten = [rufe(at.ruf("oeffne", name="windows powershell")), antwort("Offen.")] + [antwort("Gut.")] * 3
    sprich(d, "Morph, schau nach, was auf dem Desktop liegt, und hör nicht auf, bis es erledigt ist")
    fertig(d)
    assert karten(d) == [] and ("oeffne", "windows powershell") in d.hands.tat


# -- Korrektur an der Karte, ohne Taste und ohne Namen (24.12.): "Nein, schreib Dienstag" ging still verloren, und die Karte stand weiter da -----------------
AENDERT = ["Nein, schreib Dienstag statt Montag", "Schreib noch Grüsse drunter", "Ja, aber an Tom", "Mach es kürzer", "Nicht an Lea, an Tom", "Change it to Tuesday", "No, make it shorter", "Lass den letzten Satz weg", "Schreib lieber Du statt Sie"]
GEREDE = ["Nein, ich glaube, das war gestern", "Schreib mir morgen", "Mach mal die Tür zu", "Ja, aber das ist doch egal", "Kommst du heute noch?", "Digga, das ist so geil", "Und dann sagt er einfach nichts"]


@pytest.mark.parametrize("satz", AENDERT)
def test_eine_korrektur_an_der_karte_zaehlt_ohne_taste(bau, satz):  # noqa: F811
    d = wie_am_pc(bau())
    d._sentence_number, d.approval_card.voice_counts, d.approval_card.open = 1, True, True
    d.ear.began_at, d.approval_card.since = {1: time.monotonic()}, time.monotonic() - 1
    assert d._answer_without_key(satz, False) == satz
    d.approval_card.listener.in_the_room = lambda when: VIDEO  # aus einem Video zählt es nicht
    assert not d._answer_without_key(satz, False)


@pytest.mark.parametrize("satz", GEREDE)
def test_gerede_im_zimmer_ist_keine_korrektur(bau, satz):  # noqa: F811
    d = wie_am_pc(bau())
    d._sentence_number, d.approval_card.voice_counts, d.approval_card.open = 1, True, True
    d.ear.began_at, d.approval_card.since = {1: time.monotonic()}, time.monotonic() - 1
    assert d._answer_without_key(satz, False) is None
