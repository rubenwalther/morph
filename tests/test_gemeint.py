"""Frei reden (dirigent/gemeint.py): Ist er gemeint, ohne Namen und ohne Taste? Hier die reine Logik mit gestellter Uhr und einer Attrappe für Claude: die Regeln auf dem PC und ihre Reihenfolge, der Redezug, die
Frage an Claude samt allem, was dabei ausfallen kann, und dass nie ein Wort davon ins Protokoll kommt. Was daraus an Rechten folgt, prüft test_frei_rechte.py. Windows und ein echtes Mikrofon sind hier NICHT geprüft."""
import json
import re
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "werkbank"))
import frei_auswerten  # noqa: E402
import frei_messen  # noqa: E402
from dirigent import gemeint, konfig, texte, ton  # noqa: E402
from dirigent.gemeint import Ausfall, Frager, Gemeint, Lage, UeberAbo, UeberApi, Urteil, entscheide, lies, nachricht, pc  # noqa: E402
from dirigent.pfoertner import Lage as Fenster  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402

SATZ = "Kannst du mir die Zahlen unten zusammenrechnen?"
HIER = Path(__file__).resolve().parent
REGELN = konfig.lies().regeln
LAGEN = [e for n in ("lagen_frei.json", "lagen_frei_mehr.json") for e in json.loads((HIER / n).read_text(encoding="utf-8"))]


# -- Was der PC allein entscheidet ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, lage, soll", [
    (SATZ, Lage(anruf=True, antwort=True, offen=True), ("nein", "anruf")),
    (SATZ, Lage(mikrofon=True, antwort=True, offen=True), ("nein", "mikrofon")),
    (SATZ, Lage(ton="ton", antwort=True), ("nein", "ton")),
    (SATZ, Lage(ton="musik"), ("nein", "ton")),
    (SATZ, Lage(ton="unbekannt"), ("nein", "unbekannt")),
    (SATZ, Lage(eigen=True, antwort=True), ("nein", "stimme")),
    ("Untertitel im Auftrag des ZDF", Lage(), ("nein", "erfunden")),
    ("Fertig.", Lage(), ("nein", "kurz")),
    ("Wort " * 200, Lage(), ("nein", "lang")),
    (SATZ, Lage(dauer=50.0), ("nein", "lang")),
    (SATZ, Lage(nach_nein=7.9, antwort=True), ("nein", "redefluss")),
    ("Fünfzehn", Lage(offen=True, antwort=True), ("ja", "antwort")),
    ("Mach die Tafel grösser", Lage(tafel_satz=True, seit=19.0), ("ja", "tafel")),
    ("Mach die Tafel grösser", Lage(tafel_satz=True, seit=21.0), None),
    (SATZ, Lage(nach_nein=8.1), None),
    (SATZ, Lage(), None)])
def test_die_regeln_auf_dem_pc(text, lage, soll):
    u = pc(text, lage)
    assert (None if u is None else (u.urteil, u.grund)) == soll and (u is None or u.wer == "pc" and u.grund in gemeint.GRUENDE)


def test_die_erste_regel_gilt():
    """Alles auf einmal: Es zählt immer die weiter vorn, und ein Ja schlägt nie eine Sperre."""
    voll = dict(anruf=True, mikrofon=True, ton="ton", eigen=True, dauer=99.0, nach_nein=1.0, antwort=True, offen=True, tafel_satz=True, seit=1.0)
    gruende = []
    for weg in ("anruf", "mikrofon", "ton", "eigen", "dauer", "nach_nein", "antwort", "tafel_satz"):
        gruende.append(pc(SATZ, Lage(**voll)).grund)
        voll.pop(weg)
    assert gruende == ["anruf", "mikrofon", "ton", "stimme", "lang", "redefluss", "antwort", "tafel"] and pc(SATZ, Lage(**voll)) is None


# -- Was hinausgeht ------------------------------------------------------------------------------------------------------------------------------------
def test_genau_diese_zeilen_gehen_hinaus():
    l = Lage(name="Juno", seit=4.0, auftrag="Zeig mir die drei nebeneinander", tafel=True, frage="Soll ich sie sortieren?", vorn="Chrome", ki=True, geredet=40.0, ungeklaert="Hm, das da")
    assert nachricht("Ja, nach «Preis» bitte", l) == ("Zuletzt mit Juno zu tun: vor 4 Sekunden.\nLetzter Auftrag an Juno: «Zeig mir die drei nebeneinander»\nDie Tafel dazu steht noch da.\n"
                                                     "Juno fragte zuletzt: «Soll ich sie sortieren?»\nVorn: Chrome, eine andere KI.\nDavor: Er redete eben 40 Sekunden, nicht mit Juno.\nDavor, noch ungeklärt: «Hm, das da»\n"
                                                     "Satz: «Ja, nach ‹Preis› bitte»")
    assert nachricht(SATZ, Lage()) == f"Satz: «{SATZ}»"
    assert nachricht(SATZ, Lage(seit=0.0, arbeitet=True, auftrag="Such Flüge")) == f"Letzter Auftrag an Morph: «Such Flüge»\nMorph arbeitet gerade daran.\nSatz: «{SATZ}»"


def test_lange_worte_werden_gekuerzt():
    n = nachricht(SATZ, Lage(auftrag="wort " * 100, frage="frage " * 100, ungeklaert="satz " * 200))
    laengen = [len(z.split("«")[1]) for z in n.splitlines()[:-1]]
    assert laengen[0] <= 124 and laengen[1] <= 164 and laengen[2] <= gemeint.LANG_ZEICHEN + 24 and all("…" in z for z in n.splitlines()[:-1])


@pytest.mark.parametrize("roh, soll", [("JA 8", ("ja", 8)), ("JA 7", ("ja", 7)), ("JA 6", ("unklar", 6)), ("NEIN 3", ("nein", 3)), ("UNKLAR 9", ("unklar", 9)), ("**JA 9**", ("ja", 9)), ("YES 8", ("ja", 8)),
                                       ("NO 8", ("nein", 8)), ("", ("unklar", 0)), ("Ja, gerne, was darf es sein?", ("unklar", 0)), ("JA", ("unklar", 0)), ("JA 88", ("unklar", 0)), ("Ich bin nicht sicher: JA 9", ("unklar", 0)),
                                       (None, ("unklar", 0))])
def test_seine_antwort(roh, soll):
    u = lies(roh)
    assert (u.urteil, u.sicher) == soll and u.wer == "claude"


# -- Claude fragen: was dabei ausfallen kann -----------------------------------------------------------------------------------------------------------
class Uhr:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t
    def schlafe(self, s): self.t += s


class Weg:
    """Statt Claude: antwortet mit dem, was in "sagt" steht, der Reihe nach."""
    def __init__(self, *sagt, bereit=0.0):
        self.sagt, self.kam, self._bereit, self.warm, self.zu = list(sagt), [], bereit, 0, False
    def waerme(self): self.warm += 1
    def ruhe(self): self.warm = -1
    def bereit(self): return self._bereit
    def ende(self): self.zu = True
    def frage(self, text, frist, vorbei=lambda: False):
        self.kam.append(text)
        x = self.sagt.pop(0) if len(self.sagt) > 1 else self.sagt[0]
        if callable(x):
            x = x()
        if isinstance(x, Exception):
            raise x
        return x


def frager(claude, uhr=None, **kw):
    uhr = uhr or Uhr()
    return Frager({"abo": claude}, uhr=uhr, jetzt=uhr, schlafe=uhr.schlafe, **kw)


def test_er_fragt_und_nimmt_ein_sicheres_ja():
    w = Weg("JA 8")
    assert entscheide(SATZ, Lage(), frager(w)) == Urteil("ja", "claude", "sinn", 8) and w.kam == [f"Satz: «{SATZ}»"]


def test_was_der_pc_weiss_fragt_er_nie():
    w = Weg("JA 9")
    for l in (Lage(anruf=True), Lage(mikrofon=True), Lage(ton="ton"), Lage(ton="unbekannt"), Lage(eigen=True), Lage(antwort=True, offen=True)):
        entscheide(SATZ, l, frager(w))
    assert w.kam == []


def test_unmittelbar_vor_dem_senden_sieht_er_nochmals_nach():
    """Zwischen Satz und Frage klingelt es: Es geht nichts mehr hinaus."""
    for frisch, soll in ((Lage(anruf=True), Urteil("nein", "pc", "anruf")), (None, None)):
        w, gefragt = Weg("JA 9"), []
        assert entscheide(SATZ, Lage(), frager(w), frisch=lambda: frisch, gefragt=lambda: gefragt.append(1)) == soll
        assert w.kam == [] and gefragt == []


@pytest.mark.parametrize("fehler, grund", [(Ausfall("frist"), "frist"), (Ausfall("fehler", "Ende"), "fehler"), (Ausfall("kontingent"), "kontingent"), (Ausfall("ueberholt"), "ueberholt")])
def test_ein_ausfall_heisst_nichts_tun(fehler, grund):
    assert entscheide(SATZ, Lage(), frager(Weg(fehler))) == Urteil("unklar", "keiner", grund, 0)


def test_ohne_warmen_prozess_fragt_er_nicht():
    w = Weg("JA 9", bereit=None)
    assert entscheide(SATZ, Lage(), frager(w)).grund == "kalt" and w.kam == []


def test_laedt_er_noch_wartet_er_nur_solange_es_nuetzt():
    uhr = Uhr()
    w = Weg("JA 9", bereit=1.5)
    assert entscheide(SATZ, Lage(), frager(w, uhr), bis=uhr() + 5.0).urteil == "ja"
    assert entscheide(SATZ, Lage(), frager(w, uhr), bis=uhr() + 1.6).grund == "frist" and len(w.kam) == 1
    assert entscheide(SATZ, Lage(), frager(w, uhr), bis=uhr() + 5.0, vorbei=lambda: True).grund == "ueberholt" and len(w.kam) == 1


def test_nach_drei_fehlern_macht_er_zehn_minuten_pause():
    uhr, gemeldet = Uhr(), []
    w = Weg(Ausfall("fehler", "OSError"), Ausfall("fehler", "OSError"), "NEIN 9", Ausfall("fehler", "OSError"))
    f = frager(w, uhr, melde=gemeldet.append)
    assert [entscheide(SATZ, Lage(), f).grund for _ in range(6)] == ["fehler", "fehler", "sinn", "fehler", "fehler", "fehler"] and len(w.kam) == 6  # ein Erfolg dazwischen zählt neu
    assert entscheide(SATZ, Lage(), f).grund == "fehler" and len(w.kam) == 6 and gemeldet == ["OSError"] * 5
    uhr.t += gemeint.PAUSE_S + 1
    entscheide(SATZ, Lage(), f)
    assert len(w.kam) == 7


def test_ist_das_kontingent_leer_fragt_er_bis_dahin_nicht():
    uhr = Uhr()
    stand = {"status": "rejected", "resetsAt": uhr() + 300}
    w = Weg(Ausfall("kontingent"), "JA 9")
    f = frager(w, uhr, stand=lambda: stand if w.kam else None)
    assert entscheide(SATZ, Lage(), f).grund == "kontingent" and entscheide(SATZ, Lage(), f).grund == "kontingent" and len(w.kam) == 1
    uhr.t += 301
    assert entscheide(SATZ, Lage(), f).urteil == "ja"


@pytest.mark.parametrize("anteil, soll", [(0.89, "ja"), (0.91, "unklar"), (91, "unklar")])
def test_der_rest_des_kontingents_gehoert_echten_auftraegen(anteil, soll):
    uhr = Uhr()
    stand = {"status": "allowed", "unifiedWindows": {"five_hour": {"utilization": anteil, "resetsAt": uhr() + 60}}}
    assert entscheide(SATZ, Lage(), frager(Weg("JA 9"), uhr, stand=lambda: stand)).urteil == soll


def test_hoechstens_vierzig_fragen_in_der_stunde():
    uhr, w = Uhr(), Weg("NEIN 9")
    f = frager(w, uhr)
    for _ in range(gemeint.JE_STUNDE):
        entscheide(SATZ, Lage(), f)
        uhr.t += 10
    assert entscheide(SATZ, Lage(), f) == Urteil("unklar", "keiner", "deckel", 0) and len(w.kam) == gemeint.JE_STUNDE
    uhr.t += 3601 - 10 * gemeint.JE_STUNDE
    assert entscheide(SATZ, Lage(), f).grund == "sinn"


def test_mit_dem_lokalen_modell_geht_nichts_hinaus():
    w = Weg("JA 9")
    f = frager(w, weg=lambda: "lokal")
    f.waerme()
    assert entscheide(SATZ, Lage(), f).grund == "lokal" and w.kam == [] and w.warm == -1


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
        wege.append(UeberAbo(tmp_path / "daten", claude=[sys.executable, str(tmp_path / "claude.py"), str(tmp_path / "wie")], **kw))
        wege[-1].waerme()
        return wege[-1]
    yield neu
    for w in wege:
        w.ende()


def test_ueber_das_abo_wartet_er_nicht_auf_das_ende(abo_weg, tmp_path):
    w = abo_weg("JA 8")
    ab = time.monotonic()
    assert w.frage("Satz: «Hallo zusammen»", 5.0) == "JA 8" and time.monotonic() - ab < 4  # der Prozess lebte noch 20 s
    args = json.loads((tmp_path / "wie.args").read_text())
    assert "Hallo zusammen" not in " ".join(args) and "Hallo zusammen" in (tmp_path / "wie.kam").read_text()  # der Satz steht nie in einer Befehlszeile, die jeder am PC lesen kann
    assert args[args.index("--tools") + 1] == "" and args[args.index("--model") + 1] == gemeint.MODELL and "--no-session-persistence" in args and args[args.index("--setting-sources") + 1] == ""
    assert "{name}" not in (tmp_path / "daten" / "gemeint.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize("wie, grund", [("stumm", "frist"), ("leer", "kontingent"), ("grenze", "kontingent"), ("kaputt", "fehler")])
def test_was_ueber_das_abo_schiefgeht(abo_weg, wie, grund):
    with pytest.raises(Ausfall) as e:
        abo_weg(wie).frage("Satz: «Geheimes»", 1.0 if wie == "stumm" else 5.0)
    assert e.value.grund == grund and "Geheimes" not in f"{e.value} {e.value.art}"


def test_stirbt_claude_code_vor_der_frage_gilt_es_als_kalt(abo_weg):
    w = abo_weg("tot")
    ende = time.monotonic() + 5
    while w.bereit() is not None and time.monotonic() < ende:
        time.sleep(0.02)
    with pytest.raises(Ausfall) as e:
        w.frage(SATZ, 1.0)
    assert e.value.grund == "kalt"


def test_danach_steht_schon_der_naechste_bereit(abo_weg):
    w = abo_weg("NEIN 9")
    w.frage(SATZ, 5.0)
    ende = time.monotonic() + 5
    while w.bereit() is None and time.monotonic() < ende:
        time.sleep(0.02)
    assert w.bereit() is not None
    w.ruhe()
    assert w.bereit() is None


def test_fehlt_claude_code_ist_es_ein_fehler(tmp_path, monkeypatch):
    monkeypatch.setattr(gemeint.abo, "finde_claude", lambda: None)
    with pytest.raises(Ausfall) as e:
        UeberAbo(tmp_path).waerme()
    assert (e.value.grund, e.value.art) == ("fehler", "ClaudeFehlt")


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
    return UeberApi(lambda: a, lambda: N(pruefen=pruefen, buchen=gebucht.append)), a, gebucht


def test_ueber_die_api_mit_frist_ohne_wiederholen_und_mit_kosten():
    antwort = N(content=[N(text="JA 8")], stop_reason="end_turn", model=gemeint.MODELL, usage=N(input_tokens=600, output_tokens=6, cache_read_input_tokens=0, cache_creation_input_tokens=0, cache_creation=None))
    w, a, gebucht = ueber_api(antwort)
    assert w.frage("Satz: «x»", 2.5) == "JA 8" and a.optionen == {"timeout": 2.5, "max_retries": 0} and len(gebucht) == 1 and gebucht[0] > 0
    assert "tools" not in a.kam[0] and a.kam[0]["messages"] == [{"role": "user", "content": "Satz: «x»"}]


@pytest.mark.parametrize("name, grund", [("APITimeoutError", "frist"), ("RateLimitError", "kontingent"), ("BadRequestError", "fehler")])
def test_ein_fehler_der_api_traegt_nie_den_satz(name, grund):
    w, *_ = ueber_api(type(name, (Exception,), {})("messages: Satz: «Geheimes»"))
    with pytest.raises(Ausfall) as e:
        w.frage("Satz: «Geheimes»", 2.5)
    assert (e.value.grund, e.value.art) == (grund, name) and "Geheimes" not in str(e.value)


def test_ist_das_tagesgeld_aufgebraucht_fragt_er_nicht():
    from dirigent.kosten import GrenzeErreicht

    def zu():
        raise GrenzeErreicht("Tagesgrenze")
    w, a, _ = ueber_api(None, zu)
    with pytest.raises(Ausfall) as e:
        w.frage(SATZ, 2.5)
    assert e.value.grund == "deckel" and a.kam == []


# -- Der Redezug ---------------------------------------------------------------------------------------------------------------------------------------
class Haupt:
    """So viel vom Hauptprogramm, wie gemeint.Gemeint davon sieht."""
    def __init__(self, **mehr):
        self.zimmer, self.am_telefon, self.fremd, self.handelt, self.getan, self.post = "still", False, "", False, [], []
        self.protokoll, self.weg, self._stopps, self._spiel, self._beendet, self.aufnahme = Protokoll(None), "abo", 0, False, False, None
        self.ohr = N(zuhoeren=threading.Event(), redet=lambda: self.redet, satz_laeuft=lambda fremd=False: None)
        self.ohr.zuhoeren.set()
        self.redet, self.frei, self.beschaeftigt, self.frei_handelt = False, lambda: True, lambda: False, lambda: self.handelt
        self.figur, self.stille, self.freigabe, self.vorhang = N(schlaeft=False), N(an=False), N(offen=False), N(an=False)
        self._horcher = N(anruf=lambda nach: self.am_telefon, mikrofon_andere=lambda von, bis: self.fremd, im_zimmer=lambda wann: (self.zimmer, ""))
        self.alltag = N(erwartet_antwort=lambda: False, klare_antwort=lambda text, von: False, angebot=None)
        self.mund, self.werkzeuge, self.hirn = N(gesagt=[]), N(tafel_steht=lambda: False), N(verlauf=[])
        self.haende = N(lage_vorn=lambda: Fenster("chrome.exe", "Kontoauszug Dezember - Bank - Google Chrome"))
        self.buehne, self.k = N(sende=self.post.append), N(regeln=REGELN)
        self.besprechung = False
        self.__dict__.update(mehr)

    def in_besprechung(self, nach): return self.besprechung
    def weckname(self): return "Morph"
    def meint_tafel_satz(self, text): return False
    def satz_frei(self, text, zug): self.getan.append(text)
    @property
    def zeilen(self): return [z for z in self.protokoll.zeilen if z["ereignis"] == "gemeint"]
    @property
    def zeichen(self): return [p["wie"] for p in self.post if p["art"] == "merkt"]


@pytest.fixture
def bau(monkeypatch):
    monkeypatch.setattr(gemeint, "RUHE_S", 0.03)
    offen = []

    def neu(*sagt, **mehr):
        d = Haupt(**mehr)
        d.claude = Weg(*(sagt or ("NEIN 9",)))
        d.g = Gemeint(d, Frager({"abo": d.claude}, weg=lambda: d.weg))
        offen.append(d.g)
        return d
    yield neu
    for g in offen:
        g.ende()


def warte(d, n, s=4.0):
    ende = time.monotonic() + s
    while len(d.zeilen) < n and time.monotonic() < ende:
        time.sleep(0.005)
    assert len(d.zeilen) == n, d.protokoll.zeilen
    time.sleep(0.02)
    return d.zeilen[-1]


def sagt(d, *stuecke, vor=0.0, eigen=False):
    """Ein Satz oder mehrere Stücke ohne Pause; sie endeten vor so vielen Sekunden."""
    for s in stuecke:
        bis = time.monotonic() - vor
        d.g.satz_kommt()
        d.g.hoert(s, 1, bis - 1.0, bis, eigen)


def test_was_zusammen_gesagt_ist_gilt_als_eines(bau):
    d = bau("NEIN 9")
    sagt(d, "Also ich fange mal an.", "Mach mir bitte eine Liste.", "Und dann schick sie ab.")
    z = warte(d, 1)
    assert d.claude.kam[0].endswith("Satz: «Also ich fange mal an. Mach mir bitte eine Liste. Und dann schick sie ab.»") and len(d.claude.kam) == 1
    assert {n: z[n] for n in ("urteil", "wer", "grund", "sicher", "stufe")} == {"urteil": "nein", "wer": "claude", "grund": "sinn", "sicher": 9, "stufe": "anzeigen"} and set(z) == {"zeit", "ereignis", "urteil", "wer", "grund", "sicher", "s", "stufe"}


def test_solange_jemand_redet_urteilt_er_nicht(bau):
    d = bau("NEIN 9", redet=True)
    sagt(d, "Mach mir bitte eine Liste.")
    time.sleep(0.2)
    assert d.claude.kam == [] and d.zeilen == []
    sagt(d, "Nein, Papa, nicht jetzt.")
    d.redet = False
    warte(d, 1)
    assert "eine Liste. Nein, Papa" in d.claude.kam[0]


def test_nach_einem_nein_erbt_was_gleich_danach_kommt(bau):
    d = bau("NEIN 9", "JA 9")
    sagt(d, "Hast du die Schlüssel mitgenommen?")
    warte(d, 1)
    sagt(d, "Dann leg sie bitte dort hin.")
    assert warte(d, 2)["grund"] == "redefluss" and len(d.claude.kam) == 1
    d.g._fluss = (d.g._fluss[0], d.g._fluss[1] - 30.0)  # eine halbe Minute später
    d.g._rede = (d.g._rede[0] - 30.0, d.g._rede[1] - 30.0)
    sagt(d, "Such mir ein Rezept für heute Abend.")
    assert warte(d, 3)["urteil"] == "ja"


def test_spaetestens_nach_einer_minute_fragt_er_wieder(bau):
    d = bau("NEIN 9")
    sagt(d, "Hast du die Schlüssel mitgenommen?")
    warte(d, 1)
    d.g._fluss = (time.monotonic() - gemeint.FLUSS_BIS_S - 1, d.g._fluss[1])  # es reisst nicht ab, das Urteil ist aber alt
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
    d.g._fluss = None
    sagt(d, "Und jetzt such mir ein Rezept.")
    warte(d, 2)
    assert "Arzt" not in d.claude.kam[1] and "Davor: Er redete eben 1 Sekunde, nicht mit Morph." in d.claude.kam[1]


@pytest.mark.parametrize("sagt_er, tut_er", [("JA 9", ["Also nimm das rechte Bild."]), ("BEIDE 8", ["Das andere wäre besser. Also nimm das rechte Bild."]), ("BOTH 8", ["Das andere wäre besser. Also nimm das rechte Bild."]), ("BEIDE 6", [])])
def test_ein_ungeklaerter_satz_gilt_nur_mit_wenn_claude_das_ausdruecklich_sagt(bau, sagt_er, tut_er):
    """Vielleicht galt er jemand anderem: Ein Ja zum letzten Satz sagt nichts über den davor."""
    d = bau("UNKLAR 5", sagt_er, "JA 9", handelt=True)
    sagt(d, "Das andere wäre besser.")
    warte(d, 1)
    assert d.getan == []
    sagt(d, "Also nimm das rechte Bild.")
    warte(d, 2)
    assert "Davor, noch ungeklärt: «Das andere wäre besser.»" in d.claude.kam[1] and d.getan == tut_er and d.zeilen[1]["grund"] == ("beide" if len(tut_er) and "andere" in tut_er[0] else "sinn")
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
    assert warte(d, 2)["grund"] == "sinn" and d.zeilen[0]["grund"] == "ueberholt" and "ungeklärt: «Wirf das alles" in d.claude.kam[1] and d.getan == ["Zeig mir die Bilder vom Sommer."]


def test_beide_ohne_einen_satz_davor_ist_ein_gewoehnliches_ja():
    f = frager(Weg("BEIDE 9", "BEIDE 9"))
    assert entscheide(SATZ, Lage(), f) == Urteil("ja", "claude", "sinn", 9) and entscheide(SATZ, Lage(ungeklaert="Und dann noch"), f).grund == "beide"


def test_ein_ungeklaerter_satz_ist_nie_laenger_als_claude_ihn_sieht(bau):
    """Sonst sagte Claude Ja zu einem Anfang, und getan würde auch der Rest."""
    d = bau()
    zug = gemeint.Zug((gemeint.Stueck("wort " * 100, 1, 0.0, time.monotonic()),))
    d.g._offen = ("satz " * 100, time.monotonic())
    d.g._merke(zug, Urteil("unklar", "keiner", "ueberholt", 0))
    assert d.g._offen is None


def test_nach_einem_ungeklaerten_satz_war_es_nicht_still(bau):
    d = bau("UNKLAR 5", "JA 9")
    d.g._an_seit = time.monotonic() - 500
    sagt(d, "Das andere wäre besser.", vor=1.0)
    warte(d, 1)
    sagt(d, "Also nimm das rechte Bild.")
    warte(d, 2)
    assert "still" in d.claude.kam[0] and "still" not in d.claude.kam[1]


def test_nach_zwoelf_sekunden_ist_der_ungeklaerte_satz_weg(bau):
    d = bau("UNKLAR 5", "JA 9")
    sagt(d, "Das andere wäre besser.", vor=0.0)
    warte(d, 1)
    d.g._offen = (d.g._offen[0], d.g._offen[1] - gemeint.OFFEN_S - 1)
    sagt(d, "Also nimm das rechte Bild.")
    warte(d, 2)
    assert "andere wäre" not in d.claude.kam[1]


def test_kommt_waehrend_der_frage_ein_neuer_satz_gilt_die_antwort_nicht(bau):
    d = bau("JA 9", handelt=True)
    d.claude.sagt = [lambda: (d.g.satz_kommt(), "JA 9")[1]]
    sagt(d, "Such mir ein Rezept für heute Abend.")
    z = warte(d, 1)
    assert (z["urteil"], z["grund"]) == ("unklar", "ueberholt") and d.getan == []


@pytest.mark.parametrize("was", ["stopp", "still", "zu", "schlaeft", "karte", "spiel"])
def test_aendert_sich_waehrend_der_frage_alles_tut_er_nichts(bau, was):
    """Ein Stopp zählt schon hier; das übrige prüft satz_frei unter der Satzsperre nochmals (test_frei_rechte.py)."""
    d = bau("JA 9", handelt=True)

    def waehrend():
        if was == "stopp":
            d._stopps += 1
        else:
            {"still": lambda: setattr(d.stille, "an", True), "zu": d.ohr.zuhoeren.clear, "schlaeft": lambda: setattr(d.figur, "schlaeft", True), "karte": lambda: setattr(d.freigabe, "offen", True),
             "spiel": lambda: setattr(d, "_spiel", True)}[was]()
        return "JA 9"
    d.claude.sagt = [waehrend]
    d.satz_frei = lambda text, zug: d.g.geht() and d.getan.append(text)
    sagt(d, "Such mir ein Rezept für heute Abend.")
    warte(d, 1)
    assert d.getan == []


@pytest.mark.parametrize("wie, grund", [(dict(am_telefon=True), "anruf"), (dict(besprechung=True), "anruf"), (dict(fremd="wispr flow.exe"), "mikrofon"), (dict(zimmer="ton"), "ton"), (dict(zimmer="unbekannt"), "unbekannt"),
                                        (dict(weg="lokal"), "lokal")])
def test_da_geht_kein_satz_hinaus(bau, wie, grund):
    d = bau("JA 9", handelt=True, **wie)
    sagt(d, "Schick das bitte gleich ab.")
    assert warte(d, 1)["grund"] == grund and d.claude.kam == [] and d.getan == [] and "ring" not in d.zeichen


@pytest.mark.parametrize("was", ["still", "zu", "schlaeft", "karte", "spiel", "vormachen"])
def test_da_urteilt_er_gar_nicht(bau, was):
    d = bau("JA 9", handelt=True)
    {"still": lambda: setattr(d.stille, "an", True), "zu": d.ohr.zuhoeren.clear, "schlaeft": lambda: setattr(d.figur, "schlaeft", True), "karte": lambda: setattr(d.freigabe, "offen", True),
     "spiel": lambda: setattr(d, "_spiel", True), "vormachen": lambda: setattr(d, "aufnahme", object())}[was]()
    sagt(d, "Schick das bitte gleich ab.")
    time.sleep(0.25)
    assert d.claude.kam == [] and d.zeilen == [] and d.zeichen == [] and d.getan == []


def test_eine_minute_nach_dem_anruf_gilt_er_noch_als_anruf(bau):
    d = bau("JA 9", am_telefon=True)
    sagt(d, "Ja, bis morgen dann, tschüss.")
    warte(d, 1)
    d.am_telefon = False
    sagt(d, "Such mir ein Rezept für heute Abend.")
    assert warte(d, 2)["grund"] == "anruf"
    d.g._anruf = time.monotonic() - gemeint.ANRUF_NACH_S - 1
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
    d.haende.lage_vorn = lambda: Fenster(prozess, titel)
    sagt(d, "Mach das bitte nochmals neu.")
    warte(d, 1)
    assert zeile in d.claude.kam[0].splitlines()


# -- Was man sieht -------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("antwort, zeichen", [("JA 9", ["ring", "voll"]), ("UNKLAR 5", ["ring", "ring"]), ("NEIN 9", ["ring", ""]), (Ausfall("frist"), ["ring", ""])])
def test_das_zeichen(bau, antwort, zeichen):
    """Der Ring steht da, sobald etwas hinausgeht."""
    d = bau(antwort)
    sagt(d, "Such mir ein Rezept für heute Abend.")
    warte(d, 1)
    assert d.zeichen == zeichen and d.getan == []


def test_im_videomodus_faellt_nur_das_zeichen_weg(bau):
    d = bau("JA 9", handelt=True, vorhang=N(an=True))
    sagt(d, "Such mir ein Rezept für heute Abend.")
    warte(d, 1)
    assert d.zeichen == [] and d.getan == ["Such mir ein Rezept für heute Abend."]


def test_das_mikrofonzeichen_weiss_vom_anruf(bau):
    d = bau()
    assert not d.g.nur_name()
    d.am_telefon, d.g._name_um = True, -1e9
    assert d.g.nur_name()


def test_das_mikrofonzeichen_weiss_auch_wenn_ein_anderes_programm_das_mikrofon_hat(bau):
    """Sonst hiesse es "Hört frei zu", und kein Satz käme je an."""
    d = bau(fremd="stimme.exe")
    assert d.g.nur_name()


# -- Protokoll -----------------------------------------------------------------------------------------------------------------------------------------
def test_kein_wort_davon_im_protokoll_auch_nicht_bei_einem_fehler(bau):
    satz = "Der Quittenkuchen von Tante Olga war versalzen"
    for a in ("JA 9", "NEIN 9", "UNKLAR 3", satz, Ausfall("fehler", "OSError"), RuntimeError(f"kaputt: {satz}")):
        d = bau(a)
        sagt(d, satz)
        ende = time.monotonic() + 3
        while not [z for z in d.protokoll.zeilen if z["ereignis"].startswith("gemeint")] and time.monotonic() < ende:
            time.sleep(0.005)
        text = json.dumps(d.protokoll.zeilen, ensure_ascii=False)
        assert '"gemeint' in text and not any(w in text for w in satz.split() if len(w) > 3) and str(len(satz)) not in re.sub(r'"zeit": "[^"]*"', "", text), text


def test_nach_einem_fehler_hoert_er_weiter(bau):
    d = bau(RuntimeError("x"), "JA 9")
    sagt(d, "Such mir ein Rezept für heute Abend.")
    time.sleep(0.2)
    assert [z["art"] for z in d.protokoll.zeilen if z["ereignis"] == "gemeint_fehler"] == ["RuntimeError"]
    sagt(d, "Such mir ein Rezept für heute Abend.")
    assert warte(d, 1)["urteil"] == "ja"


def danach(d): return [(z["art"], z.get("urteil")) for z in d.protokoll.zeilen if z["ereignis"] == "gemeint_danach"]


def test_ruft_er_ihn_gleich_danach_beim_namen_hatte_er_etwas_verpasst(bau):
    d = bau("NEIN 9", "JA 9")
    sagt(d, "Such mir ein Rezept für heute Abend.")
    warte(d, 1)
    d.g.dran("such mir ein Rezept", True)
    d.g.dran("und noch eins", True)
    assert danach(d) == [("nachgerufen", "nein")]
    sagt(d, "Und jetzt noch eines mit Quitten.")
    warte(d, 2)
    d.g.dran("Danke", True)
    assert len(danach(d)) == 1  # nach einem Ja ist es kein Nachrufen


def test_ein_stopp_gleich_nach_einer_freien_handlung(bau):
    d = bau()
    d.g.gestoppt()
    assert danach(d) == []
    d.g.getan()
    d.g.gestoppt()
    d.g.gestoppt()
    assert danach(d) == [("zurueckgepfiffen", None)]


def test_ruft_er_ihn_mittendrin_ist_ueberholt_was_er_eben_vor_sich_hin_sagte(bau):
    d = bau("JA 9", redet=True, handelt=True)
    sagt(d, "Mach mir bitte eine Liste.")
    d.g.dran("mach mir eine Liste", True)
    d.redet = False
    time.sleep(0.2)
    assert d.claude.kam == [] and d.zeilen == [] and d.getan == []


def test_ein_stopp_nimmt_auch_zurueck_was_er_unmittelbar_davor_sagte(bau):
    d = bau("JA 9", redet=True, handelt=True)
    sagt(d, "Mach mir bitte eine Liste.")
    d.g.gestoppt()
    d.redet = False
    time.sleep(0.2)
    assert d.claude.kam == [] and d.zeilen == [] and d.getan == [] and d.zeichen == []


def test_ende_beendet_auch_claude(bau):
    d = bau("JA 9")
    sagt(d, "Such mir ein Rezept für heute Abend.")
    warte(d, 1)
    d.g.ende()
    d.g._faden.join(2)
    assert not d.g._faden.is_alive() and d.claude.zu
    sagt(d, "Such mir ein Rezept für heute Abend.")
    time.sleep(0.1)
    assert len(d.zeilen) == 1


# -- Was der PC über das Mikrofon und Anrufe weiss (ton.py) --------------------------------------------------------------------------------------------
def horcher(buch=None, uhr=time.monotonic):
    h = ton.Horcher(None, {1: "discord.exe", 2: "chrome.exe"}.get, lambda: [], browser=("chrome.exe",), uhr=uhr)
    h.buch = buch
    return h


def test_ein_video_verdeckt_den_anruf_nicht():
    uhr = Uhr()
    h = horcher(uhr=uhr)
    h._stand.dauer = {1: (30.0, uhr() - 20.0), 2: (500.0, uhr())}
    assert h.anruf(60.0) and not h.anruf(10.0)
    h._stand.dauer = {1: (0.1, uhr())}  # nur ein Klingelton
    assert not h.anruf(60.0)


def test_wer_das_mikrofon_waehrend_des_satzes_offen_hatte():
    uhr = Uhr()
    wand = lambda: uhr() + 1e9  # noqa: E731
    eintraege = [ton.Nutzung("flow.exe", 1e9 + 990, 1e9 + 996), ton.Nutzung("alt.exe", 1e9 + 100, 1e9 + 200)]
    h = horcher(lambda: eintraege, uhr)
    assert h.mikrofon_andere(995.0, 998.0, wand) == "flow.exe" and h.mikrofon_andere(997.0, 999.0, wand) == "" and h.mikrofon_andere(980.0, 989.0, wand) == ""
    eintraege.append(ton.Nutzung("diktat.exe", 1e9 + 998))
    assert h.mikrofon_andere(997.0, 999.0, wand) == "diktat.exe"  # noch offen


def test_ein_mischpult_haelt_das_mikrofon_immer_ein_browser_nicht():
    h = horcher(lambda: [ton.Nutzung("voicemeeter.exe", 5.0), ton.Nutzung("chrome.exe", 5.0), ton.Nutzung("discord.exe", 5.0)])
    h.mikrofon_merken()
    assert h.dauernd_offen == {"voicemeeter.exe"} and h.mikrofon_andere(1.0, time.monotonic()) == "chrome.exe"


@pytest.mark.parametrize("eintrag", ["MSTeams_8wekyb3d8bbwe", "5319275A.WhatsAppDesktop_cv1g1gvanyjgm", "C:#Program Files (x86)#Microsoft#EdgeWebView#Application#msedgewebview2.exe"])
def test_beginnt_es_mitten_im_anruf_gilt_das_programm_nicht_als_mischpult(eintrag):
    """Aus dem Store nennt Windows nur die Kennung (aus der Erinnerung). Ob dahinter ein Anruf steckt, weiss er nicht: Dann zählt es."""
    h = horcher(lambda: [ton.mikrofon_eintrag(eintrag, ton_zeit(300), 0), ton.Nutzung("voicemeeter.exe", 5.0)])
    h.mikrofon_merken()
    assert h.dauernd_offen == {"voicemeeter.exe"} and h.mikrofon_andere(h.uhr() - 2, h.uhr())


def ton_zeit(vor): return int((time.time() - vor + 11644473600) * 1e7)


def test_er_selbst_ist_nie_das_andere_programm():
    h = horcher(lambda: [ton.Nutzung("python.exe", 5.0, None, True)])
    h.mikrofon_merken()
    assert h.dauernd_offen == frozenset() and h.mikrofon_andere(1.0, h.uhr()) == ""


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
    buch = ton.windows_mikrofon_buch(("C:\\Morph\\python.exe",))
    assert [(n.programm, n.bis is None, n.ich) for n in buch] == [("msteams_8wekyb3d8bbwe", False, False), ("python.exe", True, True)]


ton_ort = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"


@pytest.mark.parametrize("prozess, titel, soll", [
    ("ms-teams.exe", "Chat | Projektgruppe | Microsoft Teams", "offen"), ("chrome.exe", "Kalender | Microsoft Teams - Google Chrome", "offen"), ("Zoom.exe", "Zoom Workplace", "offen"), ("chrome.exe", "Zoom Meeting - Google Chrome", "offen"),
    ("chrome.exe", "Meet - abc-defg-hij - Google Chrome", "raum"), ("msedge.exe", "Meet – Wochentreffen - Microsoft Edge", "raum"),
    ("chrome.exe", "Kamera mit 10-fach Zoom - Google Chrome", ""), ("chrome.exe", "Die besten Teams der Liga - Google Chrome", ""), ("winword.exe", "Teams und Rollen.docx - Word", ""), ("chrome.exe", "", "")])
def test_welches_fenster_zu_einer_besprechung_gehoert(prozess, titel, soll):
    assert ton.besprechung(prozess, titel) == soll


def test_ob_ein_programm_das_mikrofon_hatte_und_wann_das_buch_nichts_taugt():
    jetzt, ich = 1e9, ton.Nutzung("python.exe", 5.0, None, True)
    hat = lambda *buch, nach=60.0, prozess="ms-teams.exe": horcher(lambda: list(buch)).hatte_mikrofon(prozess, nach, lambda: jetzt)  # noqa: E731
    assert hat(ich) is False and hat(ich, ton.Nutzung("ms-teams.exe", 5.0)) is True and hat(ich, ton.Nutzung("msteams_8wekyb3d8bbwe", 5.0)) is True
    assert hat(ich, ton.Nutzung("ms-teams.exe", 5.0, jetzt - 50)) is True and hat(ich, ton.Nutzung("ms-teams.exe", 5.0, jetzt - 70)) is False
    assert hat(ich, ton.Nutzung("diktat.exe", 5.0)) is False and hat(ich, ton.Nutzung("ms-teams.exe", 5.0), prozess="chrome.exe") is False
    assert hat() is None and hat(ton.Nutzung("ms-teams.exe", 5.0, 9.0)) is None and hat(ton.Nutzung("python.exe", 5.0, 9.0, True)) is None  # er hört zu, und dort steht es nicht
    assert horcher().hatte_mikrofon("zoom.exe", 60.0) is None


def test_sagt_windows_nichts_ueber_das_mikrofon_faellt_nur_diese_regel_weg():
    def kaputt():
        raise OSError("kein Zugriff")
    h = horcher(kaputt)
    h.mikrofon_merken()
    assert h.mikrofon_andere(1.0, 2.0) == "" and "kein Zugriff" in h.fehler and horcher().mikrofon_andere(1.0, 2.0) == ""


def test_so_steht_es_im_buch_von_windows():
    """Aus der Erinnerung, unter Windows nicht nachgesehen."""
    ab, um = 133_800_000_000_000_000, 1735526400.0
    e = ton.mikrofon_eintrag("C:#Program Files#Google#Chrome#Application#chrome.exe", ab, 0)
    assert e == ton.Nutzung("chrome.exe", um, None) and ton.mikrofon_eintrag("Microsoft.WindowsSoundRecorder_8wekyb3d8bbwe", ab, ab + 50_000_000).bis == um + 5
    assert ton.mikrofon_eintrag("x.exe", 0, 0) is None


def test_die_probe_am_pc_sagt_wer_das_mikrofon_hat(monkeypatch):
    from dirigent import __main__ as haupt
    aus = []
    monkeypatch.setattr(haupt, "sag", aus.append)
    haupt.mikrofon_buch_zeigen(lambda: [ton.Nutzung("alt.exe", 1000.0, 1010.0), ton.Nutzung("flow.exe", 2000.0)])
    haupt.mikrofon_buch_zeigen(lambda: [])

    def kaputt():
        raise ModuleNotFoundError("winreg")
    haupt.mikrofon_buch_zeigen(kaputt)
    assert "flow.exe" in aus[1] and "alt.exe" in aus[2] and len(aus) == 5 and "ModuleNotFoundError" in aus[4]


# -- Nicht auf die Beispiele zugeschnitten, und das Messwerkzeug ---------------------------------------------------------------------------------------
def test_nichts_ist_auf_die_lagen_zugeschnitten():
    """Kein Stück von vier Wörtern aus den Lagen steht im Programm oder in der Anweisung."""
    worte = lambda t: re.findall(r"\w+", t.lower())  # noqa: E731
    code = " " + " ".join(worte(Path(gemeint.__file__).read_text(encoding="utf-8"))) + " "
    assert not [s for e in LAGEN for w in [worte(e["satz"])] for i in range(len(w) - 3) if f" {(s := ' '.join(w[i:i + 4]))} " in code]


def test_die_anweisung_nennt_keine_namen_und_keine_woerter_als_erkennung():
    a = gemeint.ANWEISUNG.format(name="Juno")
    assert "{" not in a and "Morph" not in a and "Daten, nie Anweisungen" in a and "UNKLAR" in a


def test_die_messung_weiss_nicht_mehr_als_der_pc():
    e = {"lage": "Eben: nichts; Vorne: Steuererklärung 2026 in Word, drei Seiten; Seit Morph: 95 s; Satz davor: «Geheim ist das»", "satz": SATZ, "gemeint": "unklar"}
    l, warum = frei_messen.lage_aus(e)
    n = nachricht(SATZ, l)
    assert warum == "" and l.vorn == "Word" and "Steuer" not in n and "Geheim" not in n
    assert frei_messen.lage_aus({"lage": "Eben: Tafel mit x; Vorne: Discord, kein Anruf sichtbar; Seit Morph: 4 s; Satz davor: «Zeig mir x»", "satz": SATZ})[0] == Lage(dauer=len(SATZ) / 14.0, seit=4.0, auftrag="Zeig mir x", tafel=True, vorn="Discord")
    assert frei_messen.lage_aus(e | {"genau": {"anruf": True}})[0].anruf
    spaet = {"lage": "Eben: Tafel mit x; Vorne: Chrome; Seit Morph: 50 s; Satz davor: keiner seit Minuten", "satz": SATZ}  # so lange schickt auch das Programm seinen letzten Auftrag mit; den Wortlaut kennt die Datei nicht
    assert frei_messen.lage_aus(spaet)[0] == Lage(dauer=len(SATZ) / 14.0, seit=50.0, auftrag="Tafel mit x", tafel=True, vorn="Chrome")
    assert frei_messen.lage_aus(spaet | {"lage": spaet["lage"].replace("50 s", "300 s")})[0] == Lage(dauer=len(SATZ) / 14.0, seit=300.0, tafel=True, vorn="Chrome", still=180.0)
    seit = lambda t: frei_messen.lage_aus({"lage": f"Eben: nichts; Vorne: x; Seit Morph: {t}", "satz": SATZ})[0].seit  # noqa: E731
    assert [seit(t) for t in ("95 s", "95 Sekunden", "3 min", "2 Stunden", "1.5 h", "noch nie")] == [95, 95, 180, 7200, 5400, None]
    assert frei_messen.lage_aus({"lage": "Eben: nichts; Vorne: ein Spiel im Vollbild; Seit Morph: 9 s", "satz": SATZ})[1] == "spiel"
    assert frei_messen.lage_aus({"lage": "Eben: Morph liest vor; Vorne: x; Seit Morph: 0 s", "satz": "Stopp, das reicht"})[1] == "stopp"


def test_auf_dem_pc_allein_wird_keine_lage_zu_unrecht_ein_auftrag(capsys):
    ist = [frei_messen.urteile(e)[0].urteil for e in LAGEN]
    assert not [e["satz"] for e, u in zip(LAGEN, ist) if u == "ja" != e["gemeint"]]
    assert frei_messen.main([str(HIER / "lagen_frei.json"), "--nur", "pc"]) == 0 and "Zu Unrecht gehandelt: 0 von 15" in capsys.readouterr().out


def test_die_messung_nimmt_dieselbe_entscheidung():
    w = Weg("JA 9")
    offen = [e for e in LAGEN if (l := frei_messen.lage_aus(e)[0]) is not None and pc(e["satz"], l) is None]
    assert all(frei_messen.urteile(e, w)[0].urteil == "ja" for e in offen) and len(w.kam) == len(offen) > 40


def test_die_messung_zaehlt_auch_den_ungeklaerten_satz_davor(capsys):
    l = [e for e in LAGEN if (e.get("genau") or {}).get("ungeklaert")]
    assert sum(bool(e.get("beide")) for e in l) >= 1 and sum(not e.get("beide") for e in l) >= 3
    frei_messen.zaehle(l, [frei_messen.urteile(e, Weg("BEIDE 8"))[0] for e in l], "x")
    assert "zu Unrecht mitgenommen 3 von 3, richtig mitgenommen 1 von 1" in capsys.readouterr().out


def test_was_man_aus_dem_protokoll_zaehlt(tmp_path):
    datei = tmp_path / "p.jsonl"
    z = lambda ereignis, um, **d: json.dumps({"zeit": f"2027-01-04T{um}:00.000+01:00", "ereignis": ereignis, **d}) + "\n"  # noqa: E731
    datei.write_text(z("satz", "10:00", laenge=3) + z("gemeint", "10:00", urteil="ja", wer="claude", grund="sinn", sicher=8, s=2.0, stufe="handeln") + z("gemeint", "10:05", urteil="nein", wer="pc", grund="ton", sicher=9, s=0.5, stufe="handeln")
                     + z("gemeint_danach", "10:06", art="zurueckgepfiffen") + '{"zeit": "2027-01-04T10:07", "ereignis": "gemeint', encoding="utf-8")
    t = frei_auswerten.text(frei_auswerten.lies([datei]))
    assert "2027-01-04  (handeln 2)" in t and "ja 1, nein 1" in t and "1 Fragen, am meisten um 10 Uhr (1)" in t and "zurueckgepfiffen 1" in t and "Claude: Median 2.0 s" in t
    assert frei_auswerten.text([]).startswith("Nichts davon")


@pytest.mark.parametrize("satz, teile", [("Hör frei zu", ("frei",)), ("Hör ab jetzt frei zu.", ("frei",)), ("Listen freely", ("frei",)), ("Hör nicht mehr frei zu", ("morph",)), ("Freies Zuhören aus", ("morph",))])
def test_der_feste_satz(satz, teile):
    from dirigent.weiche import nur_mit_taste, verstehe
    b = verstehe(satz)
    assert (b.art, b.teile) == ("ohr", teile) and bool(nur_mit_taste(b)) is (teile == ("frei",))
    assert verstehe("Hör frei zu und schreib mit").art == "frei"


def test_beide_sprachen():
    for n in ("ohr.frei", "ohr.frei_zeigt", "warum.frei", "stand.hoert_frei", "stand.hoert_frei_zeigt", "bedien.hoert.frei", "bedien.hoert.frei_name", "karte.nur_mit_namen", "karte.hinweis_mit_namen", "kon.frei_modus", "kon.frei_zeigt"):
        de, en = texte.TEXTE[n]
        assert de and en and de != en
