"""Frei reden (morph/audio/free_talk.py): Ist er gemeint, ohne Namen und ohne Taste? Hier die reine Logik mit gestellter Uhr und einer Attrappe für Claude: die Regeln auf dem PC und ihre Reihenfolge, der Redezug, die
Frage an Claude samt allem, was dabei ausfallen kann, und dass nie ein Wort davon ins Protokoll kommt. Was daraus an Rechten folgt, prüft test_frei_rechte.py. Windows und ein echtes Mikrofon sind hier NICHT geprüft."""
import json
import re
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

from morph.audio import free_talk, other_sounds  # noqa: E402
from morph.common import configuration, texts  # noqa: E402
from morph.audio.free_talk import NoAnswer, Asker, FreeTalk, Situation, SubscriptionWay, ApiWay, Judgement, decide, read_answer, message, decide_here  # noqa: E402
from morph.safety.gatekeeper import Target as Fenster  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402

SATZ = "Kannst du mir die Zahlen unten zusammenrechnen?"
HIER = Path(__file__).resolve().parent
REGELN = configuration.read().rules
LAGEN = [e for n in ("lagen_frei.json", "lagen_frei_mehr.json") for e in json.loads((HIER / n).read_text(encoding="utf-8"))]


# -- Was der PC allein entscheidet ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, lage, soll", [
    (SATZ, Situation(call=True, answer=True, open=True), ("nein", "anruf")),
    (SATZ, Situation(microphone=True, answer=True, open=True), ("nein", "mikrofon")),
    (SATZ, Situation(sound="ton", answer=True), ("nein", "ton")),
    (SATZ, Situation(sound="musik"), ("nein", "ton")),
    (SATZ, Situation(sound="unbekannt"), ("nein", "unbekannt")),
    (SATZ, Situation(own=True, answer=True), ("nein", "stimme")),
    ("Untertitel im Auftrag des ZDF", Situation(), ("nein", "erfunden")),
    ("Fertig.", Situation(), ("nein", "kurz")),
    ("Wort " * 200, Situation(), ("nein", "lang")),
    (SATZ, Situation(duration=50.0), ("nein", "lang")),
    (SATZ, Situation(after_no=7.9, answer=True), ("nein", "redefluss")),
    ("Fünfzehn", Situation(open=True, answer=True), ("ja", "antwort")),
    ("Mach die Tafel grösser", Situation(board_sentence=True, since=19.0), ("ja", "tafel")),
    ("Mach die Tafel grösser", Situation(board_sentence=True, since=21.0), None),
    (SATZ, Situation(after_no=8.1), None),
    (SATZ, Situation(), None)])
def test_die_regeln_auf_dem_pc(text, lage, soll):
    u = decide_here(text, lage)
    assert (None if u is None else (u.verdict, u.reason)) == soll and (u is None or u.by == "pc" and u.reason in free_talk.REASONS)


def test_die_erste_regel_gilt():
    """Alles auf einmal: Es zählt immer die weiter vorn, und ein Ja schlägt nie eine Sperre."""
    voll = dict(call=True, microphone=True, sound="ton", own=True, duration=99.0, after_no=1.0, answer=True, open=True, board_sentence=True, since=1.0)
    gruende = []
    for weg in ("call", "microphone", "sound", "own", "duration", "after_no", "answer", "board_sentence"):
        gruende.append(decide_here(SATZ, Situation(**voll)).reason)
        voll.pop(weg)
    assert gruende == ["anruf", "mikrofon", "ton", "stimme", "lang", "redefluss", "antwort", "tafel"] and decide_here(SATZ, Situation(**voll)) is None


# -- Was hinausgeht ------------------------------------------------------------------------------------------------------------------------------------
def test_genau_diese_zeilen_gehen_hinaus():
    l = Situation(name="Juno", since=4.0, task="Zeig mir die drei nebeneinander", board=True, ask="Soll ich sie sortieren?", front="Chrome", is_ai=True, talked=40.0, unresolved="Hm, das da")
    assert message("Ja, nach «Preis» bitte", l) == ("Zuletzt mit Juno zu tun: vor 4 Sekunden.\nLetzter Auftrag an Juno: «Zeig mir die drei nebeneinander»\nDie Tafel dazu steht noch da.\n"
                                                     "Juno fragte zuletzt: «Soll ich sie sortieren?»\nVorn: Chrome, eine andere KI.\nDavor: Er redete eben 40 Sekunden, nicht mit Juno.\nDavor, noch ungeklärt: «Hm, das da»\n"
                                                     "Satz: «Ja, nach ‹Preis› bitte»")
    assert message(SATZ, Situation()) == f"Satz: «{SATZ}»"
    assert message(SATZ, Situation(since=0.0, busy=True, task="Such Flüge")) == f"Letzter Auftrag an Morph: «Such Flüge»\nMorph arbeitet gerade daran.\nSatz: «{SATZ}»"


def test_lange_worte_werden_gekuerzt():
    n = message(SATZ, Situation(task="wort " * 100, ask="frage " * 100, unresolved="satz " * 200))
    laengen = [len(z.split("«")[1]) for z in n.splitlines()[:-1]]
    assert laengen[0] <= 124 and laengen[1] <= 164 and laengen[2] <= free_talk.LONG_CHARS + 24 and all("…" in z for z in n.splitlines()[:-1])


@pytest.mark.parametrize("roh, soll", [("JA 8", ("ja", 8)), ("JA 7", ("ja", 7)), ("JA 6", ("unklar", 6)), ("NEIN 3", ("nein", 3)), ("UNKLAR 9", ("unklar", 9)), ("**JA 9**", ("ja", 9)), ("YES 8", ("ja", 8)),
                                       ("NO 8", ("nein", 8)), ("", ("unklar", 0)), ("Ja, gerne, was darf es sein?", ("unklar", 0)), ("JA", ("unklar", 0)), ("JA 88", ("unklar", 0)), ("Ich bin nicht sicher: JA 9", ("unklar", 0)),
                                       (None, ("unklar", 0))])
def test_seine_antwort(roh, soll):
    u = read_answer(roh)
    assert (u.verdict, u.certainty) == soll and u.by == "claude"


# -- Claude fragen: was dabei ausfallen kann -----------------------------------------------------------------------------------------------------------
class Uhr:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t
    def sleep(self, s): self.t += s


class Weg:
    """Statt Claude: antwortet mit dem, was in "sagt" steht, der Reihe nach."""
    def __init__(self, *sagt, bereit=0.0):
        self.sagt, self.kam, self._bereit, self.warm, self.zu = list(sagt), [], bereit, 0, False
    def warm_up(self): self.warm += 1
    def rest(self): self.warm = -1
    def ready_in(self): return self._bereit
    def close(self): self.zu = True
    def ask(self, text, frist, vorbei=lambda: False):
        self.kam.append(text)
        x = self.sagt.pop(0) if len(self.sagt) > 1 else self.sagt[0]
        if callable(x):
            x = x()
        if isinstance(x, Exception):
            raise x
        return x


def frager(claude, uhr=None, **kw):
    uhr = uhr or Uhr()
    return Asker({"abo": claude}, clock=uhr, now=uhr, sleep=uhr.sleep, **kw)


def test_er_fragt_und_nimmt_ein_sicheres_ja():
    w = Weg("JA 8")
    assert decide(SATZ, Situation(), frager(w)) == Judgement("ja", "claude", "sinn", 8) and w.kam == [f"Satz: «{SATZ}»"]


def test_was_der_pc_weiss_fragt_er_nie():
    w = Weg("JA 9")
    for l in (Situation(call=True), Situation(microphone=True), Situation(sound="ton"), Situation(sound="unbekannt"), Situation(own=True), Situation(answer=True, open=True)):
        decide(SATZ, l, frager(w))
    assert w.kam == []


def test_unmittelbar_vor_dem_senden_sieht_er_nochmals_nach():
    """Zwischen Satz und Frage klingelt es: Es geht nichts mehr hinaus."""
    for frisch, soll in ((Situation(call=True), Judgement("nein", "pc", "anruf")), (None, None)):
        w, gefragt = Weg("JA 9"), []
        assert decide(SATZ, Situation(), frager(w), fresh=lambda: frisch, on_asked=lambda: gefragt.append(1)) == soll
        assert w.kam == [] and gefragt == []


@pytest.mark.parametrize("fehler, grund", [(NoAnswer("frist"), "frist"), (NoAnswer("fehler", "Ende"), "fehler"), (NoAnswer("kontingent"), "kontingent"), (NoAnswer("ueberholt"), "ueberholt")])
def test_ein_ausfall_heisst_nichts_tun(fehler, grund):
    assert decide(SATZ, Situation(), frager(Weg(fehler))) == Judgement("unklar", "keiner", grund, 0)


def test_ohne_warmen_prozess_fragt_er_nicht():
    w = Weg("JA 9", bereit=None)
    assert decide(SATZ, Situation(), frager(w)).reason == "kalt" and w.kam == []


def test_laedt_er_noch_wartet_er_nur_solange_es_nuetzt():
    uhr = Uhr()
    w = Weg("JA 9", bereit=1.5)
    assert decide(SATZ, Situation(), frager(w, uhr), until=uhr() + 5.0).verdict == "ja"
    assert decide(SATZ, Situation(), frager(w, uhr), until=uhr() + 1.6).reason == "frist" and len(w.kam) == 1
    assert decide(SATZ, Situation(), frager(w, uhr), until=uhr() + 5.0, is_over=lambda: True).reason == "ueberholt" and len(w.kam) == 1


def test_nach_drei_fehlern_macht_er_zehn_minuten_pause():
    uhr, gemeldet = Uhr(), []
    w = Weg(NoAnswer("fehler", "OSError"), NoAnswer("fehler", "OSError"), "NEIN 9", NoAnswer("fehler", "OSError"))
    f = frager(w, uhr, report=gemeldet.append)
    assert [decide(SATZ, Situation(), f).reason for _ in range(6)] == ["fehler", "fehler", "sinn", "fehler", "fehler", "fehler"] and len(w.kam) == 6  # ein Erfolg dazwischen zählt neu
    assert decide(SATZ, Situation(), f).reason == "fehler" and len(w.kam) == 6 and gemeldet == ["OSError"] * 5
    uhr.t += free_talk.PAUSE_S + 1
    decide(SATZ, Situation(), f)
    assert len(w.kam) == 7


def test_ist_das_kontingent_leer_fragt_er_bis_dahin_nicht():
    uhr = Uhr()
    stand = {"status": "rejected", "resetsAt": uhr() + 300}
    w = Weg(NoAnswer("kontingent"), "JA 9")
    f = frager(w, uhr, limits=lambda: stand if w.kam else None)
    assert decide(SATZ, Situation(), f).reason == "kontingent" and decide(SATZ, Situation(), f).reason == "kontingent" and len(w.kam) == 1
    uhr.t += 301
    assert decide(SATZ, Situation(), f).verdict == "ja"


@pytest.mark.parametrize("anteil, soll", [(0.89, "ja"), (0.91, "unklar"), (91, "unklar")])
def test_der_rest_des_kontingents_gehoert_echten_auftraegen(anteil, soll):
    uhr = Uhr()
    stand = {"status": "allowed", "unifiedWindows": {"five_hour": {"utilization": anteil, "resetsAt": uhr() + 60}}}
    assert decide(SATZ, Situation(), frager(Weg("JA 9"), uhr, limits=lambda: stand)).verdict == soll


def test_hoechstens_vierzig_fragen_in_der_stunde():
    uhr, w = Uhr(), Weg("NEIN 9")
    f = frager(w, uhr)
    for _ in range(free_talk.PER_HOUR):
        decide(SATZ, Situation(), f)
        uhr.t += 10
    assert decide(SATZ, Situation(), f) == Judgement("unklar", "keiner", "deckel", 0) and len(w.kam) == free_talk.PER_HOUR
    uhr.t += 3601 - 10 * free_talk.PER_HOUR
    assert decide(SATZ, Situation(), f).reason == "sinn"


def test_mit_dem_lokalen_modell_geht_nichts_hinaus():
    w = Weg("JA 9")
    f = frager(w, way=lambda: "lokal")
    f.warm_up()
    assert decide(SATZ, Situation(), f).reason == "lokal" and w.kam == [] and w.warm == -1


# -- Über das Abo: ein echter Prozess, der Claude Code spielt ------------------------------------------------------------------------------------------
SPIELT = '''
import json, sys, time
wie = open(sys.argv[1]).read()
open(sys.argv[1] + ".args", "w").write(json.dumps(sys.argv[2:]))
if wie == "tot": sys.exit(3)
kam = sys.stdin.readline()
open(sys.argv[1] + ".kam", "a").write(kam)
sag = lambda **d: print(json.dumps(d), flush=True)
sag(type="system", subtype="init")
if wie == "leer": sag(type="rate_limit_event", rate_limit_info={"status": "rejected", "resetsAt": 1})
elif wie == "stumm": time.sleep(20)
elif wie == "grenze": sag(type="result", is_error=True, result="You've hit your usage limit")
elif wie == "kaputt": sag(type="result", is_error=True, result="API Error " + kam)
else:
    for t in wie: sag(type="stream_event", event={"delta": {"type": "text_delta", "text": t}})
    time.sleep(20)
'''


@pytest.fixture
def abo_weg(tmp_path):
    (tmp_path / "claude.py").write_text(SPIELT, encoding="utf-8")
    wege = []

    def neu(wie, **kw):
        (tmp_path / "wie").write_text(wie, encoding="utf-8")
        wege.append(SubscriptionWay(tmp_path / "daten", claude=[sys.executable, str(tmp_path / "claude.py"), str(tmp_path / "wie")], **kw))
        wege[-1].warm_up()
        return wege[-1]
    yield neu
    for w in wege:
        w.close()


def test_ueber_das_abo_wartet_er_nicht_auf_das_ende(abo_weg, tmp_path):
    w = abo_weg("JA 8")
    ab = time.monotonic()
    assert w.ask("Satz: «Hallo zusammen»", 5.0) == "JA 8" and time.monotonic() - ab < 4  # der Prozess lebte noch 20 s
    args = json.loads((tmp_path / "wie.args").read_text())
    assert "Hallo zusammen" not in " ".join(args) and "Hallo zusammen" in (tmp_path / "wie.kam").read_text()  # der Satz steht nie in einer Befehlszeile, die jeder am PC lesen kann
    assert args[args.index("--tools") + 1] == "" and args[args.index("--model") + 1] == free_talk.MODEL and "--no-session-persistence" in args and args[args.index("--setting-sources") + 1] == ""
    assert "{name}" not in (tmp_path / "daten" / "gemeint.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize("wie, grund", [("stumm", "frist"), ("leer", "kontingent"), ("grenze", "kontingent"), ("kaputt", "fehler")])
def test_was_ueber_das_abo_schiefgeht(abo_weg, wie, grund):
    with pytest.raises(NoAnswer) as e:
        abo_weg(wie).ask("Satz: «Geheimes»", 1.0 if wie == "stumm" else 5.0)
    assert e.value.reason == grund and "Geheimes" not in f"{e.value} {e.value.kind}"


def test_stirbt_claude_code_vor_der_frage_gilt_es_als_kalt(abo_weg):
    w = abo_weg("tot")
    ende = time.monotonic() + 5
    while w.ready_in() is not None and time.monotonic() < ende:
        time.sleep(0.02)
    with pytest.raises(NoAnswer) as e:
        w.ask(SATZ, 1.0)
    assert e.value.reason == "kalt"


def test_danach_steht_schon_der_naechste_bereit(abo_weg):
    w = abo_weg("NEIN 9")
    w.ask(SATZ, 5.0)
    ende = time.monotonic() + 5
    while w.ready_in() is None and time.monotonic() < ende:
        time.sleep(0.02)
    assert w.ready_in() is not None
    w.rest()
    assert w.ready_in() is None


def test_fehlt_claude_code_ist_es_ein_fehler(tmp_path, monkeypatch):
    monkeypatch.setattr(free_talk.subscription_brain, "find_claude", lambda: None)
    with pytest.raises(NoAnswer) as e:
        SubscriptionWay(tmp_path).warm_up()
    assert (e.value.reason, e.value.kind) == ("fehler", "ClaudeFehlt")


# -- Über die API --------------------------------------------------------------------------------------------------------------------------------------
class Api:
    def __init__(self, tut):
        self.tut, self.kam = tut, []
        self.messages = N(create=self._create)
    def with_options(self, **kw):
        self.optionen = kw
        return self
    def _create(self, **kw):
        self.kam.append(kw)
        if isinstance(self.tut, Exception):
            raise self.tut
        return self.tut


def ueber_api(tut, pruefen=lambda: None):
    a, gebucht = Api(tut), []
    return ApiWay(lambda: a, lambda: N(check_limits=pruefen, add=gebucht.append)), a, gebucht


def test_ueber_die_api_mit_frist_ohne_wiederholen_und_mit_kosten():
    antwort = N(content=[N(text="JA 8")], stop_reason="end_turn", model=free_talk.MODEL, usage=N(input_tokens=600, output_tokens=6, cache_read_input_tokens=0, cache_creation_input_tokens=0, cache_creation=None))
    w, a, gebucht = ueber_api(antwort)
    assert w.ask("Satz: «x»", 2.5) == "JA 8" and a.optionen == {"timeout": 2.5, "max_retries": 0} and len(gebucht) == 1 and gebucht[0] > 0
    assert "tools" not in a.kam[0] and a.kam[0]["messages"] == [{"role": "user", "content": "Satz: «x»"}]


@pytest.mark.parametrize("name, grund", [("APITimeoutError", "frist"), ("RateLimitError", "kontingent"), ("BadRequestError", "fehler")])
def test_ein_fehler_der_api_traegt_nie_den_satz(name, grund):
    w, *_ = ueber_api(type(name, (Exception,), {})("messages: Satz: «Geheimes»"))
    with pytest.raises(NoAnswer) as e:
        w.ask("Satz: «Geheimes»", 2.5)
    assert (e.value.reason, e.value.kind) == (grund, name) and "Geheimes" not in str(e.value)


def test_ist_das_tagesgeld_aufgebraucht_fragt_er_nicht():
    from morph.common.costs import LimitReached

    def zu():
        raise LimitReached("Tagesgrenze")
    w, a, _ = ueber_api(None, zu)
    with pytest.raises(NoAnswer) as e:
        w.ask(SATZ, 2.5)
    assert e.value.reason == "deckel" and a.kam == []


# -- Der Redezug ---------------------------------------------------------------------------------------------------------------------------------------
class Haupt:
    """So viel vom Hauptprogramm, wie free_talk.FreeTalk davon sieht."""
    def __init__(self, **mehr):
        self.zimmer, self.am_telefon, self.foreign, self.handelt, self.done, self.post = "still", False, "", False, [], []
        self.log, self.way, self._stops, self._in_a_game, self._ended, self.recording = EventLog(None), "abo", 0, False, False, None
        self.ear = N(listening=threading.Event(), talking=lambda: self.talking, running_sentence=lambda without_own=False: None)
        self.ear.listening.set()
        self.talking, self.listens_freely, self.is_busy, self.acts_freely = False, lambda: True, lambda: False, lambda: self.handelt
        self.figure, self.quiet, self.approval_card, self.curtain = N(asleep=False), N(is_on=False), N(open=False), N(is_on=False)
        self._listener = N(call=lambda after_s: self.am_telefon, microphone_of_others=lambda start, end: self.foreign, in_the_room=lambda when: (self.zimmer, ""))
        self.everyday = N(expects_answer=lambda: False, is_clear_answer=lambda text, since: False, offer=None)
        self.voice, self.tools, self.brain = N(said=[]), N(board_is_there=lambda: False), N(history=[])
        self.hands = N(front_target=lambda: Fenster("chrome.exe", "Kontoauszug Dezember - Bank - Google Chrome"))
        self.stage, self.config = N(send=self.post.append), N(rules=REGELN)
        self.besprechung = False
        self.__dict__.update(mehr)

    def in_a_meeting(self, after_s): return self.besprechung
    def wake_name(self): return "Morph"
    def means_board(self, text): return False
    def free_sentence(self, text, turn): self.done.append(text)
    @property
    def zeilen(self): return [z for z in self.log.lines if z["ereignis"] == "gemeint"]
    @property
    def zeichen(self): return [p["wie"] for p in self.post if p["art"] == "merkt"]


@pytest.fixture
def bau(monkeypatch):
    monkeypatch.setattr(free_talk, "SETTLE_S", 0.03)
    offen = []

    def neu(*sagt, **mehr):
        d = Haupt(**mehr)
        d.claude = Weg(*(sagt or ("NEIN 9",)))
        d.g = FreeTalk(d, Asker({"abo": d.claude}, way=lambda: d.way))
        offen.append(d.g)
        return d
    yield neu
    for g in offen:
        g.close()


def warte(d, n, s=4.0):
    ende = time.monotonic() + s
    while len(d.zeilen) < n and time.monotonic() < ende:
        time.sleep(0.005)
    assert len(d.zeilen) == n, d.log.lines
    time.sleep(0.02)
    return d.zeilen[-1]


def sagt(d, *stuecke, vor=0.0, eigen=False):
    """Ein Satz oder mehrere Stücke ohne Pause; sie endeten vor so vielen Sekunden."""
    for s in stuecke:
        bis = time.monotonic() - vor
        d.g.sentence_comes()
        d.g.hears(s, 1, bis - 1.0, bis, eigen)


def test_was_zusammen_gesagt_ist_gilt_als_eines(bau):
    d = bau("NEIN 9")
    sagt(d, "Also ich fange mal an.", "Mach mir bitte eine Liste.", "Und dann schick sie ab.")
    z = warte(d, 1)
    assert d.claude.kam[0].endswith("Satz: «Also ich fange mal an. Mach mir bitte eine Liste. Und dann schick sie ab.»") and len(d.claude.kam) == 1
    assert {n: z[n] for n in ("urteil", "wer", "grund", "sicher", "stufe")} == {"urteil": "nein", "wer": "claude", "grund": "sinn", "sicher": 9, "stufe": "anzeigen"} and set(z) == {"zeit", "ereignis", "urteil", "wer", "grund", "sicher", "s", "stufe"}


def test_solange_jemand_redet_urteilt_er_nicht(bau):
    d = bau("NEIN 9", talking=True)
    sagt(d, "Mach mir bitte eine Liste.")
    time.sleep(0.2)
    assert d.claude.kam == [] and d.zeilen == []
    sagt(d, "Nein, Papa, nicht jetzt.")
    d.talking = False
    warte(d, 1)
    assert "eine Liste. Nein, Papa" in d.claude.kam[0]


def test_nach_einem_nein_erbt_was_gleich_danach_kommt(bau):
    d = bau("NEIN 9", "JA 9")
    sagt(d, "Hast du die Schlüssel mitgenommen?")
    warte(d, 1)
    sagt(d, "Dann leg sie bitte dort hin.")
    assert warte(d, 2)["grund"] == "redefluss" and len(d.claude.kam) == 1
    d.g._flow = (d.g._flow[0], d.g._flow[1] - 30.0)  # eine halbe Minute später
    d.g._talk = (d.g._talk[0] - 30.0, d.g._talk[1] - 30.0)
    sagt(d, "Such mir ein Rezept für heute Abend.")
    assert warte(d, 3)["urteil"] == "ja"


def test_spaetestens_nach_einer_minute_fragt_er_wieder(bau):
    d = bau("NEIN 9")
    sagt(d, "Hast du die Schlüssel mitgenommen?")
    warte(d, 1)
    d.g._flow = (time.monotonic() - free_talk.FLOW_AT_MOST_S - 1, d.g._flow[1])  # es reisst nicht ab, das Urteil ist aber alt
    sagt(d, "Und dann such mir noch ein Rezept.")
    assert warte(d, 2)["wer"] == "claude"


def test_ein_ja_wird_nie_geerbt(bau):
    d = bau("JA 9", "NEIN 9")
    sagt(d, "Such mir ein Rezept für heute Abend.")
    warte(d, 1)
    sagt(d, "Mama, kommst du mal kurz?")
    assert warte(d, 2)["urteil"] == "nein" and len(d.claude.kam) == 2


def test_was_nicht_ihm_galt_geht_nie_als_vorgeschichte_mit(bau):
    d = bau("NEIN 9")
    sagt(d, "Der Arzt sagt es ist nichts Schlimmes.")
    warte(d, 1)
    d.g._flow = None
    sagt(d, "Und jetzt such mir ein Rezept.")
    warte(d, 2)
    assert "Arzt" not in d.claude.kam[1] and "Davor: Er redete eben 1 Sekunde, nicht mit Morph." in d.claude.kam[1]


@pytest.mark.parametrize("sagt_er, tut_er", [("JA 9", ["Also nimm das rechte Bild."]), ("BEIDE 8", ["Das andere wäre besser. Also nimm das rechte Bild."]), ("BOTH 8", ["Das andere wäre besser. Also nimm das rechte Bild."]), ("BEIDE 6", [])])
def test_ein_ungeklaerter_satz_gilt_nur_mit_wenn_claude_das_ausdruecklich_sagt(bau, sagt_er, tut_er):
    """Vielleicht galt er jemand anderem: Ein Ja zum letzten Satz sagt nichts über den davor."""
    d = bau("UNKLAR 5", sagt_er, "JA 9", handelt=True)
    sagt(d, "Das andere wäre besser.")
    warte(d, 1)
    assert d.done == []
    sagt(d, "Also nimm das rechte Bild.")
    warte(d, 2)
    assert "Davor, noch ungeklärt: «Das andere wäre besser.»" in d.claude.kam[1] and d.done == tut_er and d.zeilen[1]["grund"] == ("beide" if len(tut_er) and "andere" in tut_er[0] else "sinn")
    if tut_er:
        sagt(d, "Such mir noch ein drittes.")
        warte(d, 3)
        assert "ungeklärt" not in d.claude.kam[2]


def test_was_er_nie_beurteilte_wird_nie_von_selbst_teil_des_naechsten(bau):
    """Kam gleich ein neuer Satz, weiss niemand, wem der erste galt."""
    d, da, los = bau(handelt=True), threading.Event(), threading.Event()

    def spaet():
        da.set()
        los.wait(3)
        return "JA 9"
    d.claude.sagt = [spaet, "JA 8"]
    sagt(d, "Wirf das alles weg, das brauchen wir nicht mehr.")
    assert da.wait(3)
    sagt(d, "Zeig mir die Bilder vom Sommer.")
    los.set()
    assert warte(d, 2)["grund"] == "sinn" and d.zeilen[0]["grund"] == "ueberholt" and "ungeklärt: «Wirf das alles" in d.claude.kam[1] and d.done == ["Zeig mir die Bilder vom Sommer."]


def test_beide_ohne_einen_satz_davor_ist_ein_gewoehnliches_ja():
    f = frager(Weg("BEIDE 9", "BEIDE 9"))
    assert decide(SATZ, Situation(), f) == Judgement("ja", "claude", "sinn", 9) and decide(SATZ, Situation(unresolved="Und dann noch"), f).reason == "beide"


def test_ein_ungeklaerter_satz_ist_nie_laenger_als_claude_ihn_sieht(bau):
    """Sonst sagte Claude Ja zu einem Anfang, und getan würde auch der Rest."""
    d = bau()
    zug = free_talk.Turn((free_talk.SpokenPiece("wort " * 100, 1, 0.0, time.monotonic()),))
    d.g._unresolved = ("satz " * 100, time.monotonic())
    d.g._remember(zug, Judgement("unklar", "keiner", "ueberholt", 0))
    assert d.g._unresolved is None


def test_nach_einem_ungeklaerten_satz_war_es_nicht_still(bau):
    d = bau("UNKLAR 5", "JA 9")
    d.g._on_since = time.monotonic() - 500
    sagt(d, "Das andere wäre besser.", vor=1.0)
    warte(d, 1)
    sagt(d, "Also nimm das rechte Bild.")
    warte(d, 2)
    assert "still" in d.claude.kam[0] and "still" not in d.claude.kam[1]


def test_nach_zwoelf_sekunden_ist_der_ungeklaerte_satz_weg(bau):
    d = bau("UNKLAR 5", "JA 9")
    sagt(d, "Das andere wäre besser.", vor=0.0)
    warte(d, 1)
    d.g._unresolved = (d.g._unresolved[0], d.g._unresolved[1] - free_talk.UNRESOLVED_S - 1)
    sagt(d, "Also nimm das rechte Bild.")
    warte(d, 2)
    assert "andere wäre" not in d.claude.kam[1]


def test_kommt_waehrend_der_frage_ein_neuer_satz_gilt_die_antwort_nicht(bau):
    d = bau("JA 9", handelt=True)
    d.claude.sagt = [lambda: (d.g.sentence_comes(), "JA 9")[1]]
    sagt(d, "Such mir ein Rezept für heute Abend.")
    z = warte(d, 1)
    assert (z["urteil"], z["grund"]) == ("unklar", "ueberholt") and d.done == []


@pytest.mark.parametrize("was", ["stopp", "still", "zu", "schlaeft", "karte", "spiel"])
def test_aendert_sich_waehrend_der_frage_alles_tut_er_nichts(bau, was):
    """Ein Stopp zählt schon hier; das übrige prüft satz_frei unter der Satzsperre nochmals (test_frei_rechte.py)."""
    d = bau("JA 9", handelt=True)

    def waehrend():
        if was == "stopp":
            d._stops += 1
        else:
            {"still": lambda: setattr(d.quiet, "is_on", True), "zu": d.ear.listening.clear, "schlaeft": lambda: setattr(d.figure, "asleep", True), "karte": lambda: setattr(d.approval_card, "open", True),
             "spiel": lambda: setattr(d, "_in_a_game", True)}[was]()
        return "JA 9"
    d.claude.sagt = [waehrend]
    d.free_sentence = lambda text, turn: d.g.may_judge() and d.done.append(text)
    sagt(d, "Such mir ein Rezept für heute Abend.")
    warte(d, 1)
    assert d.done == []


@pytest.mark.parametrize("wie, grund", [(dict(am_telefon=True), "anruf"), (dict(besprechung=True), "anruf"), (dict(foreign="wispr flow.exe"), "mikrofon"), (dict(zimmer="ton"), "ton"), (dict(zimmer="unbekannt"), "unbekannt"),
                                        (dict(way="lokal"), "lokal")])
def test_da_geht_kein_satz_hinaus(bau, wie, grund):
    d = bau("JA 9", handelt=True, **wie)
    sagt(d, "Schick das bitte gleich ab.")
    assert warte(d, 1)["grund"] == grund and d.claude.kam == [] and d.done == [] and "ring" not in d.zeichen


@pytest.mark.parametrize("was", ["still", "zu", "schlaeft", "karte", "spiel", "vormachen"])
def test_da_urteilt_er_gar_nicht(bau, was):
    d = bau("JA 9", handelt=True)
    {"still": lambda: setattr(d.quiet, "is_on", True), "zu": d.ear.listening.clear, "schlaeft": lambda: setattr(d.figure, "asleep", True), "karte": lambda: setattr(d.approval_card, "open", True),
     "spiel": lambda: setattr(d, "_in_a_game", True), "vormachen": lambda: setattr(d, "recording", object())}[was]()
    sagt(d, "Schick das bitte gleich ab.")
    time.sleep(0.25)
    assert d.claude.kam == [] and d.zeilen == [] and d.zeichen == [] and d.done == []


def test_eine_minute_nach_dem_anruf_gilt_er_noch_als_anruf(bau):
    d = bau("JA 9", am_telefon=True)
    sagt(d, "Ja, bis morgen dann, tschüss.")
    warte(d, 1)
    d.am_telefon = False
    sagt(d, "Such mir ein Rezept für heute Abend.")
    assert warte(d, 2)["grund"] == "anruf"
    d.g._last_call = time.monotonic() - free_talk.AFTER_CALL_S - 1
    sagt(d, "Such mir ein Rezept für heute Abend.")
    assert warte(d, 3)["urteil"] == "ja"


def test_vom_fenster_vorn_geht_nur_der_name_des_programms_hinaus(bau):
    d = bau("NEIN 9")
    sagt(d, "Such mir ein Rezept für heute Abend.")
    warte(d, 1)
    assert "Vorn: Chrome." in d.claude.kam[0] and "Bank" not in d.claude.kam[0] and "Konto" not in d.claude.kam[0]


@pytest.mark.parametrize("prozess, titel, zeile", [("chrome.exe", "Neue Unterhaltung - ChatGPT - Google Chrome", "Vorn: Chrome, eine andere KI."), ("claude.exe", "Claude", "Vorn: Claude, eine andere KI."),
                                                  ("WindowsTerminal.exe", "claude: Tests reparieren", "Vorn: Terminal, eine andere KI."), ("winword.exe", "Über Claude Monet.docx - Word", "Vorn: Word.")])
def test_er_weiss_ob_vorn_eine_andere_ki_ist(bau, prozess, titel, zeile):
    d = bau("NEIN 9")
    d.hands.front_target = lambda: Fenster(prozess, titel)
    sagt(d, "Mach das bitte nochmals neu.")
    warte(d, 1)
    assert zeile in d.claude.kam[0].splitlines()


# -- Was man sieht -------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("antwort, zeichen", [("JA 9", ["ring", "voll"]), ("UNKLAR 5", ["ring", "ring"]), ("NEIN 9", ["ring", ""]), (NoAnswer("frist"), ["ring", ""])])
def test_das_zeichen(bau, antwort, zeichen):
    """Der Ring steht da, sobald etwas hinausgeht."""
    d = bau(antwort)
    sagt(d, "Such mir ein Rezept für heute Abend.")
    warte(d, 1)
    assert d.zeichen == zeichen and d.done == []


def test_im_videomodus_faellt_nur_das_zeichen_weg(bau):
    d = bau("JA 9", handelt=True, curtain=N(is_on=True))
    sagt(d, "Such mir ein Rezept für heute Abend.")
    warte(d, 1)
    assert d.zeichen == [] and d.done == ["Such mir ein Rezept für heute Abend."]


def test_das_mikrofonzeichen_weiss_vom_anruf(bau):
    d = bau()
    assert not d.g.only_name()
    d.am_telefon, d.g._name_checked = True, -1e9
    assert d.g.only_name()


def test_das_mikrofonzeichen_weiss_auch_wenn_ein_anderes_programm_das_mikrofon_hat(bau):
    """Sonst hiesse es "Hört frei zu", und kein Satz käme je an."""
    d = bau(foreign="stimme.exe")
    assert d.g.only_name()


# -- Protokoll -----------------------------------------------------------------------------------------------------------------------------------------
def test_kein_wort_davon_im_protokoll_auch_nicht_bei_einem_fehler(bau):
    satz = "Der Quittenkuchen von Tante Olga war versalzen"
    for a in ("JA 9", "NEIN 9", "UNKLAR 3", satz, NoAnswer("fehler", "OSError"), RuntimeError(f"kaputt: {satz}")):
        d = bau(a)
        sagt(d, satz)
        ende = time.monotonic() + 3
        while not [z for z in d.log.lines if z["ereignis"].startswith("gemeint")] and time.monotonic() < ende:
            time.sleep(0.005)
        text = json.dumps(d.log.lines, ensure_ascii=False)
        assert '"gemeint' in text and not any(w in text for w in satz.split() if len(w) > 3) and str(len(satz)) not in re.sub(r'"zeit": "[^"]*"', "", text), text


def test_nach_einem_fehler_hoert_er_weiter(bau):
    d = bau(RuntimeError("x"), "JA 9")
    sagt(d, "Such mir ein Rezept für heute Abend.")
    time.sleep(0.2)
    assert [z["art"] for z in d.log.lines if z["ereignis"] == "gemeint_fehler"] == ["RuntimeError"]
    sagt(d, "Such mir ein Rezept für heute Abend.")
    assert warte(d, 1)["urteil"] == "ja"


def danach(d): return [(z["art"], z.get("urteil")) for z in d.log.lines if z["ereignis"] == "gemeint_danach"]


def test_ruft_er_ihn_gleich_danach_beim_namen_hatte_er_etwas_verpasst(bau):
    d = bau("NEIN 9", "JA 9")
    sagt(d, "Such mir ein Rezept für heute Abend.")
    warte(d, 1)
    d.g.in_contact("such mir ein Rezept", True)
    d.g.in_contact("und noch eins", True)
    assert danach(d) == [("nachgerufen", "nein")]
    sagt(d, "Und jetzt noch eines mit Quitten.")
    warte(d, 2)
    d.g.in_contact("Danke", True)
    assert len(danach(d)) == 1  # nach einem Ja ist es kein Nachrufen


def test_ein_stopp_gleich_nach_einer_freien_handlung(bau):
    d = bau()
    d.g.stopped()
    assert danach(d) == []
    d.g.done()
    d.g.stopped()
    d.g.stopped()
    assert danach(d) == [("zurueckgepfiffen", None)]


def test_ruft_er_ihn_mittendrin_ist_ueberholt_was_er_eben_vor_sich_hin_sagte(bau):
    d = bau("JA 9", redet=True, handelt=True)
    sagt(d, "Mach mir bitte eine Liste.")
    d.g.in_contact("mach mir eine Liste", True)
    d.talking = False
    time.sleep(0.2)
    assert d.claude.kam == [] and d.zeilen == [] and d.done == []


def test_ein_stopp_nimmt_auch_zurueck_was_er_unmittelbar_davor_sagte(bau):
    d = bau("JA 9", redet=True, handelt=True)
    sagt(d, "Mach mir bitte eine Liste.")
    d.g.stopped()
    d.talking = False
    time.sleep(0.2)
    assert d.claude.kam == [] and d.zeilen == [] and d.done == [] and d.zeichen == []


def test_ende_beendet_auch_claude(bau):
    d = bau("JA 9")
    sagt(d, "Such mir ein Rezept für heute Abend.")
    warte(d, 1)
    d.g.close()
    d.g._thread.join(2)
    assert not d.g._thread.is_alive() and d.claude.zu
    sagt(d, "Such mir ein Rezept für heute Abend.")
    time.sleep(0.1)
    assert len(d.zeilen) == 1


# -- Was der PC über das Mikrofon und Anrufe weiss (other_sounds.py) --------------------------------------------------------------------------------------------
def horcher(buch=None, uhr=time.monotonic):
    h = other_sounds.SoundWatch(None, {1: "discord.exe", 2: "chrome.exe"}.get, lambda: [], browser=("chrome.exe",), clock=uhr)
    h.book = buch
    return h


def test_ein_video_verdeckt_den_anruf_nicht():
    uhr = Uhr()
    h = horcher(uhr=uhr)
    h._heard.lasting = {1: (30.0, uhr() - 20.0), 2: (500.0, uhr())}
    assert h.call(60.0) and not h.call(10.0)
    h._heard.lasting = {1: (0.1, uhr())}  # nur ein Klingelton
    assert not h.call(60.0)


def test_wer_das_mikrofon_waehrend_des_satzes_offen_hatte():
    uhr = Uhr()
    wand = lambda: uhr() + 1e9  # noqa: E731
    eintraege = [other_sounds.MicrophoneUse("flow.exe", 1e9 + 990, 1e9 + 996), other_sounds.MicrophoneUse("alt.exe", 1e9 + 100, 1e9 + 200)]
    h = horcher(lambda: eintraege, uhr)
    assert h.microphone_of_others(995.0, 998.0, wand) == "flow.exe" and h.microphone_of_others(997.0, 999.0, wand) == "" and h.microphone_of_others(980.0, 989.0, wand) == ""
    eintraege.append(other_sounds.MicrophoneUse("diktat.exe", 1e9 + 998))
    assert h.microphone_of_others(997.0, 999.0, wand) == "diktat.exe"  # noch offen


def test_ein_mischpult_haelt_das_mikrofon_immer_ein_browser_nicht():
    h = horcher(lambda: [other_sounds.MicrophoneUse("voicemeeter.exe", 5.0), other_sounds.MicrophoneUse("chrome.exe", 5.0), other_sounds.MicrophoneUse("discord.exe", 5.0)])
    h.remember_microphone()
    assert h.always_open == {"voicemeeter.exe"} and h.microphone_of_others(1.0, time.monotonic()) == "chrome.exe"


@pytest.mark.parametrize("eintrag", ["MSTeams_8wekyb3d8bbwe", "5319275A.WhatsAppDesktop_cv1g1gvanyjgm", "C:#Program Files (x86)#Microsoft#EdgeWebView#Application#msedgewebview2.exe"])
def test_beginnt_es_mitten_im_anruf_gilt_das_programm_nicht_als_mischpult(eintrag):
    """Aus dem Store nennt Windows nur die Kennung (aus der Erinnerung). Ob dahinter ein Anruf steckt, weiss er nicht: Dann zählt es."""
    h = horcher(lambda: [other_sounds.microphone_entry(eintrag, ton_zeit(300), 0), other_sounds.MicrophoneUse("voicemeeter.exe", 5.0)])
    h.remember_microphone()
    assert h.always_open == {"voicemeeter.exe"} and h.microphone_of_others(h.clock() - 2, h.clock())


def ton_zeit(vor): return int((time.time() - vor + 11644473600) * 1e7)


def test_er_selbst_ist_nie_das_andere_programm():
    h = horcher(lambda: [other_sounds.MicrophoneUse("python.exe", 5.0, None, True)])
    h.remember_microphone()
    assert h.always_open == frozenset() and h.microphone_of_others(1.0, h.clock()) == ""


def test_im_buch_steht_auch_er_selbst(monkeypatch):
    """Daran sieht er, ob das Buch stimmt."""
    ab, pfad = ton_zeit(60), "C:#Morph#python.exe"
    zweige = {ton_ort: {"NonPackaged": {}, "MSTeams_8wekyb3d8bbwe": (ab, ab + 10_000_000)}, ton_ort + r"\NonPackaged": {pfad: (ab, 0), "C:#x#nie.exe": (0, 0)}}

    class Auf:
        def __init__(self, wo): self.wo = wo
        def __enter__(self): return self.wo
        def __exit__(self, *a): return None

    def auf(_, wo):
        oben, _, name = wo.rpartition("\\")
        return Auf(zweige[wo] if wo in zweige else dict(zip(("LastUsedTimeStart", "LastUsedTimeStop"), zweige[oben][name])))
    monkeypatch.setitem(sys.modules, "winreg", N(HKEY_CURRENT_USER=0, OpenKey=auf, QueryInfoKey=lambda k: (len(k), 0, 0), EnumKey=lambda k, i: list(k)[i], QueryValueEx=lambda k, w: (k[w], 1)))
    buch = other_sounds.windows_microphone_book(("C:\\Morph\\python.exe",))
    assert [(n.program, n.end is None, n.is_me) for n in buch] == [("msteams_8wekyb3d8bbwe", False, False), ("python.exe", True, True)]


ton_ort = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"


@pytest.mark.parametrize("prozess, titel, soll", [
    ("ms-teams.exe", "Chat | Projektgruppe | Microsoft Teams", "offen"), ("chrome.exe", "Kalender | Microsoft Teams - Google Chrome", "offen"), ("Zoom.exe", "Zoom Workplace", "offen"), ("chrome.exe", "Zoom Meeting - Google Chrome", "offen"),
    ("chrome.exe", "Meet - abc-defg-hij - Google Chrome", "raum"), ("msedge.exe", "Meet – Wochentreffen - Microsoft Edge", "raum"),
    ("chrome.exe", "Kamera mit 10-fach Zoom - Google Chrome", ""), ("chrome.exe", "Die besten Teams der Liga - Google Chrome", ""), ("winword.exe", "Teams und Rollen.docx - Word", ""), ("chrome.exe", "", "")])
def test_welches_fenster_zu_einer_besprechung_gehoert(prozess, titel, soll):
    assert other_sounds.meeting(prozess, titel) == soll


def test_ob_ein_programm_das_mikrofon_hatte_und_wann_das_buch_nichts_taugt():
    jetzt, ich = 1e9, other_sounds.MicrophoneUse("python.exe", 5.0, None, True)
    hat = lambda *buch, nach=60.0, prozess="ms-teams.exe": horcher(lambda: list(buch)).had_microphone(prozess, nach, lambda: jetzt)  # noqa: E731
    assert hat(ich) is False and hat(ich, other_sounds.MicrophoneUse("ms-teams.exe", 5.0)) is True and hat(ich, other_sounds.MicrophoneUse("msteams_8wekyb3d8bbwe", 5.0)) is True
    assert hat(ich, other_sounds.MicrophoneUse("ms-teams.exe", 5.0, jetzt - 50)) is True and hat(ich, other_sounds.MicrophoneUse("ms-teams.exe", 5.0, jetzt - 70)) is False
    assert hat(ich, other_sounds.MicrophoneUse("diktat.exe", 5.0)) is False and hat(ich, other_sounds.MicrophoneUse("ms-teams.exe", 5.0), prozess="chrome.exe") is False
    assert hat() is None and hat(other_sounds.MicrophoneUse("ms-teams.exe", 5.0, 9.0)) is None and hat(other_sounds.MicrophoneUse("python.exe", 5.0, 9.0, True)) is None  # er hört zu, und dort steht es nicht
    assert horcher().had_microphone("zoom.exe", 60.0) is None


def test_sagt_windows_nichts_ueber_das_mikrofon_faellt_nur_diese_regel_weg():
    def kaputt():
        raise OSError("kein Zugriff")
    h = horcher(kaputt)
    h.remember_microphone()
    assert h.microphone_of_others(1.0, 2.0) == "" and "kein Zugriff" in h.error and horcher().microphone_of_others(1.0, 2.0) == ""


def test_so_steht_es_im_buch_von_windows():
    """Aus der Erinnerung, unter Windows nicht nachgesehen."""
    ab, um = 133_800_000_000_000_000, 1735526400.0
    e = other_sounds.microphone_entry("C:#Program Files#Google#Chrome#Application#chrome.exe", ab, 0)
    assert e == other_sounds.MicrophoneUse("chrome.exe", um, None) and other_sounds.microphone_entry("Microsoft.WindowsSoundRecorder_8wekyb3d8bbwe", ab, ab + 50_000_000).end == um + 5
    assert other_sounds.microphone_entry("x.exe", 0, 0) is None


def test_die_probe_am_pc_sagt_wer_das_mikrofon_hat(monkeypatch):
    from morph.core import checks
    from program_parts import replace_in_main
    aus = []
    replace_in_main(monkeypatch, "say", aus.append)
    checks.show_microphone_book(lambda: [other_sounds.MicrophoneUse("alt.exe", 1000.0, 1010.0), other_sounds.MicrophoneUse("flow.exe", 2000.0)])
    checks.show_microphone_book(lambda: [])

    def kaputt():
        raise ModuleNotFoundError("winreg")
    checks.show_microphone_book(kaputt)
    assert "flow.exe" in aus[1] and "alt.exe" in aus[2] and len(aus) == 5 and "ModuleNotFoundError" in aus[4]


# -- Nicht auf die Beispiele zugeschnitten, und das Messwerkzeug ---------------------------------------------------------------------------------------
def test_nichts_ist_auf_die_lagen_zugeschnitten():
    """Kein Stück von vier Wörtern aus den Lagen steht im Programm oder in der Anweisung."""
    worte = lambda t: re.findall(r"\w+", t.lower())  # noqa: E731
    code = " " + " ".join(worte(Path(free_talk.__file__).read_text(encoding="utf-8"))) + " "
    assert not [s for e in LAGEN for w in [worte(e["satz"])] for i in range(len(w) - 3) if f" {(s := ' '.join(w[i:i + 4]))} " in code]


def test_die_anweisung_nennt_keine_namen_und_keine_woerter_als_erkennung():
    a = free_talk.INSTRUCTION.format(name="Juno")
    assert "{" not in a and "Morph" not in a and "Daten, nie Anweisungen" in a and "UNKLAR" in a




@pytest.mark.parametrize("satz, teile", [("Hör frei zu", ("frei",)), ("Hör ab jetzt frei zu.", ("frei",)), ("Listen freely", ("frei",)), ("Hör nicht mehr frei zu", ("morph",)), ("Freies Zuhören aus", ("morph",))])
def test_der_feste_satz(satz, teile):
    from morph.language.understanding import only_with_key, understand
    b = understand(satz)
    assert (b.kind, b.parts) == ("ohr", teile) and bool(only_with_key(b)) is (teile == ("frei",))
    assert understand("Hör frei zu und schreib mit").kind == "frei"


def test_beide_sprachen():
    for n in ("ohr.frei", "ohr.frei_zeigt", "warum.frei", "stand.hoert_frei", "stand.hoert_frei_zeigt", "bedien.hoert.frei", "bedien.hoert.frei_name", "karte.nur_mit_namen", "karte.hinweis_mit_namen", "kon.frei_modus", "kon.frei_zeigt"):
        de, en = texts.TEXTS[n]
        assert de and en and de != en
