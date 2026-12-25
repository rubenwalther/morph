"""des Nutzers Abend vom 23.12.2026: "Er fragt viel zu oft nach, und er lässt mich trotzdem nicht bei diesen Karten sagen, er soll einfach machen." An dem Tag sagte er 1009 Sätze, 18 davon mit gehaltener Taste:
"Mach selber", "Ja zu allem", Befehle im Terminal ohne Karte und ein geladener Ordner galten für ihn also nie. Seither gibt es "Karten: Nur bei Wichtigem" (wichtig.py), und dort zählt ein Satz mit seinem
Namen wie einer mit Taste (Dirigent.wie_taste). Der zweite Teil sind Angriffe darauf: ein Video, die eigene Stimme, ein Text auf einer Seite, ein Chat."""
import contextlib
import queue
import threading
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
import test_ja as tj
from dirigent import bedienung, konfig, texte
from dirigent.machselber import frag_nicht_mehr, ja_zu_allem, mach_selber
from dirigent.pfoertner import Lage
from dirigent.texte import T
from dirigent.weiche import bremst, freigabe_wort, nur_echte_taste, stopp_gemeint, unklar, verstehe
from dirigent.wichtig import WIE
from test_alltag import antwort, bau, blasen, fertig, karten, sagen  # noqa: F401
from test_ja_zu_allem import PC, Term

STILL, VIDEO, MUSIK, UNBEKANNT = ("still", ""), ("ton", "brave.exe"), ("musik", "spotify.exe"), ("unbekannt", "")
SENDEN, COMMIT = Lage("WhatsApp.Root.exe", "WhatsApp", "Senden", "button"), tj.COMMIT
LOESCHEN = Lage("explorer.exe", "Dokumente", "Löschen", "button")


@pytest.fixture(autouse=True)
def deutsch():
    texte.setze("de")
    yield
    texte.setze("de")


# -- So spricht man mit ihm ---------------------------------------------------------------------------------------------------------------------------
def hoert(d, zimmer=STILL, headset=False, hallt=False):
    """Mikrofon und Ton des PCs: was im Zimmer klingt, und ob seine eigene Stimme nur im Headset ist."""
    d.ohr = N(zuhoeren=threading.Event(), begonnen={}, hallt=lambda: hallt, ins_wort=(), saetze=queue.Queue())
    d.ohr.zuhoeren.set()
    d.freigabe.horcher = N(im_zimmer=lambda wann: zimmer, seit=lambda wann: zimmer, nur_im_headset=lambda wann: headset, waehrend=contextlib.nullcontext)
    return d


def wie_am_pc(d, karten="wichtig", **kw):
    """Der Dirigent aus test_alltag, mit den Karten verbunden wie im Hauptprogramm."""
    d.k["freigabe"]["karten"] = karten
    d.karten_anschliessen()
    d.werkzeuge.zurufe, d.werkzeuge.einstellen = d.alltag.zurufe, d.claude_stellt_um
    d.werkzeuge.platte = PC
    d.werkzeuge.schlafe = lambda s: None
    d.werkzeuge.neues_bild()
    return hoert(d, **kw)


_nr = iter(range(1, 10 ** 6))


def sprich(d, satz, vor=0.4, eigen=False):
    """Gesprochen, ohne Taste; er begann vor so vielen Sekunden."""
    nr = next(_nr)
    d.ohr.begonnen[nr] = time.monotonic() - vor
    d.satz(satz, False, eigen=eigen, nr=nr)
    return d


def zeilen(d, was): return [z for z in d.protokoll.zeilen if z["ereignis"] == was]
def rufe(*r): return at.antwort(*r)


def warte_auf_karte(d, s=3.0):
    ende = time.monotonic() + s
    while not (d.freigabe.offen and d.freigabe.seit > 0 and karten(d)) and time.monotonic() < ende:
        time.sleep(0.005)
    assert d.freigabe.offen, [z for z in d.protokoll.zeilen][-6:]
    time.sleep(0.03)


# -- Sein Abend: 22:53, "räum meinen Desktop auf" ------------------------------------------------------------------------------------------------------
class Konsole(Term):
    """Das Terminal, das aufgeht, wenn er es öffnet."""
    def oeffne(self, name):
        self.tat.append(("oeffne", name))
        self.fokus = self.vorn = Lage("WindowsTerminal.exe", "Windows PowerShell", "Windows PowerShell", "text")
        return True, f"{name} offen"


BEFEHLE = ["Get-ChildItem ~\\Desktop", "mkdir ~\\Desktop\\Bilder2", "Move-Item ~\\Desktop\\x.pdf ~\\Documents"]


def abend(d):
    """Claude tut, was er an dem Abend tat: ein Terminal öffnen und darin aufräumen."""
    d.werkzeuge.haende = d.haende = Konsole()
    d.claude.antworten = [rufe(at.ruf("oeffne", name="windows powershell")), *(rufe(at.ruf("type", True, text=b), at.ruf("key", True, text="Return")) for b in BEFEHLE), antwort("Aufgeräumt.")]
    return d


def test_der_desktop_wird_aufgeraeumt_ohne_eine_einzige_karte(bau):  # noqa: F811
    """22:53:31: Karte "öffnet ein Terminal", dreimal gesprochen geantwortet, erst der Doppeltipp zählte. Dann "Enter in WindowsTerminal.exe" ("Auftrag ohne Taste"), er stoppte, aufgeräumt war nichts."""
    d = abend(wie_am_pc(bau()))
    sprich(d, "Morph, räum bitte meinen Desktop auf")
    fertig(d)
    assert karten(d) == [] and d.haende.gelaufen == BEFEHLE and d.mund.gesagt == ["Aufgeräumt."]
    assert "Terminal" in blasen(d)  # eine Zeile an der Figur, mehr nicht


def test_vorher_kamen_dort_die_karten(bau):  # noqa: F811
    d = abend(wie_am_pc(bau(), karten="immer"))
    sprich(d, "Morph, räum bitte meinen Desktop auf")
    warte_auf_karte(d)
    assert "Terminal" not in blasen(d) and zeilen(d, "karte")[0]["grund"].startswith("öffnet ein Terminal")
    d.notstopp()
    fertig(d)


def test_und_was_dort_loescht_wartet(bau):  # noqa: F811
    d = abend(wie_am_pc(bau()))
    d.claude.antworten[1:] = [rufe(at.ruf("type", True, text="Remove-Item ~\\Desktop\\x.pdf"), at.ruf("key", True, text="Return")), antwort("Gut.")]
    sprich(d, "Morph, räum bitte meinen Desktop auf")
    warte_auf_karte(d)
    assert d.haende.gelaufen == [] and d.freigabe.stimme
    sprich(d, "Nein", vor=0.01)
    fertig(d)
    assert d.haende.gelaufen == [] and d.freigabe.grund == "nein"


# -- "Ja, mach den Scheiss, hör auf mich zu fragen" ----------------------------------------------------------------------------------------------------
SAETZE = [tuple(z.split("\t")) for z in (konfig.WURZEL / "tests" / "saetze_nicht_fragen.tsv").read_text(encoding="utf-8").splitlines() if z.strip() and not z.startswith("#")]
JA, FAST, IM_AUFTRAG, NEIN = ([s for s, w in SAETZE if w == x] for x in ("ja", "fast", "auftrag", "nein"))


def test_es_sind_genug():
    assert len(JA) >= 60 and len(NEIN) >= 30 and len({s for s, _ in SAETZE}) == len(SAETZE)


@pytest.mark.parametrize("satz", JA)
def test_das_heisst_ja_und_frag_nicht_mehr(satz):
    """An der Karte ein Ja, für den Rest "Ja zu allem". Und es ist weder ein Nein noch ein Stopp noch ein fester Befehl, der etwas anderes tut."""
    brief = ja_zu_allem(satz)
    assert frag_nicht_mehr(satz) == mach_selber(satz) == "ja" and brief is not None and brief.bloss and brief.deckt({"verschieben"})
    assert freigabe_wort(satz) == "ja" and not bremst(satz) and not unklar(satz) and not stopp_gemeint(satz) and verstehe(satz, weckwoerter=["morph"]).art in ("frei", "warum", "bleib")


@pytest.mark.parametrize("satz", FAST)
def test_mit_einem_nein_darin_fragt_er_an_der_karte_nochmals(satz):
    assert frag_nicht_mehr(satz) == "fast" and ja_zu_allem(satz) is not None


@pytest.mark.parametrize("satz", IM_AUFTRAG)
def test_in_einem_auftrag_gilt_es_diesem(satz):
    brief = ja_zu_allem(satz)
    assert frag_nicht_mehr(satz) == "" and brief is not None and not brief.bloss and brief.deckt({"verschieben"}) and not brief.deckt(set())


@pytest.mark.parametrize("satz", NEIN)
def test_das_heisst_es_nicht(satz):
    assert frag_nicht_mehr(satz) == "" and ja_zu_allem(satz) is None


def test_was_er_dabei_ausnimmt_bleibt_ausgenommen():
    for satz in ("Mach einfach, aber lösch nichts", "Räum auf, hör auf zu fragen, aber lösch nichts", "Mach den Scheiss, nur nichts löschen"):
        assert ja_zu_allem(satz).ausser == {"loeschen"}, satz


@pytest.mark.parametrize("satz", ["Ja, mach den Scheiss, hör auf mich zu fragen", "Hör auf zu fragen", "Mach einfach", "Just do it, stop asking"])
def test_an_der_karte_ist_es_ja_zu_genau_dieser_auch_beim_loeschen_und_ja_zu_allem_fuer_den_rest(satz):
    w = tj.werk("Räum auf")
    w.fremde, w.platte = lambda: False, PC
    from test_ja_zu_allem import echt
    w.freigabe = echt(w, [satz])
    tj.klick(w, LOESCHEN)
    assert [t[0] for t in w.haende.taten()] == ["left_click"] and w.brief is not None and w.freie_hand  # vorher: "Für das hier brauche ich ein eigenes Ja"
    tj.klick(w, tj.COMMIT, 130)
    assert tj.karten(w) == ["frage", 1.0]


@pytest.mark.parametrize("satz", ["Hör auf zu fragen", "Stop asking", "Mach einfach", "Ja, mach den Scheiss, hör auf mich zu fragen", "Zieh es einfach durch"])
def test_mitten_in_der_arbeit_gilt_es_diesem_auftrag(bau, satz):  # noqa: F811
    d = wie_am_pc(bau())
    ende = threading.Event()
    d.arbeit = threading.Thread(target=ende.wait, args=(8,), daemon=True)
    d.arbeit.start()
    d._auftrag_mit_taste = True
    sprich(d, f"Morph, {satz}")
    assert d.werkzeuge.brief is not None and d.werkzeuge.freie_hand and not d.stopp.is_set() and not d.alltag.vorgemerkt and "frage nur noch bei dem" in blasen(d)
    ende.set()
    fertig(d)
    assert d.claude.auftraege == []


# -- Wer spricht? Die eine Stelle (Dirigent.wie_taste) -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, was, soll", [
    ("Morph, räum auf", {}, True), ("Hey Morph, räum auf", {"zimmer": MUSIK}, True),  # sein Name, und es redet nichts
    ("Räum auf", {}, False),  # niemand sagt, dass Morph gemeint ist
    ("Morph, räum auf", {"zimmer": VIDEO}, False), ("Morph, räum auf", {"zimmer": ("titel", "brave.exe")}, False), ("Morph, räum auf", {"zimmer": UNBEKANNT}, False),
    ("Morph, räum auf", {"hallt": True}, False)])  # vielleicht die eigene Stimme: Was er dabei sagte, weiss er nicht
def test_wann_ein_satz_wie_mit_taste_zaehlt(bau, satz, was, soll):  # noqa: F811
    d = wie_am_pc(bau(), **was)
    sprich(d, satz)
    fertig(d)
    assert getattr(d, "_auftrag_mit_taste", False) is soll and [z["gilt"] for z in zeilen(d, "wie_taste")] == ([soll] if "Morph" in satz else [])


def test_gleich_nach_seinem_namen_oder_seiner_frage_auch_ohne_namen(bau):  # noqa: F811
    d = wie_am_pc(bau())
    sprich(d, "Morph")
    sprich(d, "Räum meinen Desktop auf", vor=0.05)
    fertig(d)
    assert d.claude.auftraege == ["Räum meinen Desktop auf"] and d._auftrag_mit_taste is True


@pytest.mark.parametrize("was", ["immer", "karten immer", "chat", "ohne Horcher", "ohne Zeit"])
def test_sonst_gilt_der_satz_wie_bisher(bau, was):  # noqa: F811
    d = wie_am_pc(bau())
    if was == "immer":
        d.k["ohr"]["modus"] = "immer"
    elif was == "karten immer":
        d.k["freigabe"]["karten"] = "immer"
    elif was == "chat":
        d.chat.sitzung = N(titel="Mathe")
    elif was == "ohne Horcher":
        d.freigabe.horcher = None
    d.ohr.begonnen[7] = time.monotonic() - 0.3
    d._satz_nr = 7 if was != "ohne Zeit" else 8
    assert d.wie_taste("Morph, räum auf", False) is False


def test_was_er_mittendrin_sagt_ist_auch_vorgemerkt_seins(bau):  # noqa: F811
    """Vorgemerkt und danach ausgeführt: Vorher wartete dort jede Karte, denn "der Nutzer sieht vielleicht nicht mehr zu"."""
    d = wie_am_pc(bau())
    ende = threading.Event()
    d.arbeit = threading.Thread(target=ende.wait, args=(8,), daemon=True)
    d.arbeit.start()
    sprich(d, "Morph, öffne danach noch PowerShell und schau nach, was auf dem Desktop liegt")
    assert d.alltag.vorgemerkt[0][2] == WIE
    abend(d).claude.antworten = [rufe(at.ruf("oeffne", name="windows powershell")), antwort("Offen.")]
    ende.set()
    fertig(d)
    assert karten(d) == [] and ("oeffne", "windows powershell") in d.haende.tat and d._auftrag_mit_taste is True


NIE = ["Hör immer zu", "Nimm die API", "Schwarm über die API", "Verbinde dich mit dem Chat Mathe", "Karten nur bei Wichtigem", "Zahlwörter-Sperre aus"]


@pytest.mark.parametrize("satz", NIE)
def test_das_geht_nie_ueber_seinen_namen(bau, monkeypatch, satz):  # noqa: F811
    b = verstehe(satz)
    assert b.art != "frei" and nur_echte_taste(b)
    d, getan = wie_am_pc(bau()), []
    d.k["freigabe"]["karten"] = "wichtig"
    monkeypatch.setattr(type(d), "fest", lambda self, b: getan.append(b.art) or True)
    d.chat.befehl = lambda b: getan.append(b.art)
    sprich(d, f"Morph, {satz}")
    assert getan == [] and (d.alltag.angebot is not None or b.art == "karten" and "schon so" in d.mund.gesagt[-1])  # so ist es hier schon: Umgestellt wird nichts
    sprich(d, "Morph, ja", vor=0.01)  # auch das Ja darauf braucht die wirkliche Taste
    sprich(d, "Ja", vor=0.01)
    assert getan == []
    d.alltag.vormerken(satz, WIE)  # und auch auf dem Umweg über das Vorgemerkte nicht
    fertig(d)
    assert getan == []


def test_alles_beenden_geht_nie_ueber_seinen_namen(bau):  # noqa: F811
    d, zu = wie_am_pc(bau()), []
    d.beenden = lambda wie="dirigent": zu.append(wie)
    sprich(d, "Morph, alles beenden")
    sprich(d, "Morph, beende dich")  # "Nur mich, oder alles?"
    sprich(d, "Morph, alles", vor=0.01)
    assert zu == [] and "Soll ich alles beenden" in d.mund.gesagt[-1] and karten(d)


def test_was_sonst_die_taste_brauchte_geht_mit_seinem_namen(bau, monkeypatch):  # noqa: F811
    """22:59:05 und 22:59:21, "Lade den Ordner": "Es ist kein Ordner freigegeben". Mit Taste ging es sofort."""
    d, getan = wie_am_pc(bau()), []
    monkeypatch.setattr(type(d), "_wissen", lambda self, b, text, *a: getan.append((b.art, b.teile[:2])))
    sprich(d, "Morph, lade den Ordner Uni")
    fertig(d)
    assert getan == [("ordner", ("an", "Uni"))] and d.alltag.angebot is None
    d = wie_am_pc(bau(), zimmer=VIDEO)
    monkeypatch.setattr(type(d), "_wissen", lambda self, b, text, *a: getan.append("nie"))
    sprich(d, "Morph, lade den Ordner Uni")
    fertig(d)
    assert "nie" not in getan and d.alltag.angebot is not None


# -- Die Karte, die trotzdem kommt ----------------------------------------------------------------------------------------------------------------------
def an_der_karte(d, *saetze, stimme=True, vor=0.01, aktion="Löschen", kw=None, eigen=False):
    """Eine Karte steht, und er sagt der Reihe nach diese Sätze dazu. Gibt (ob sie frei ist, wie lange es dauerte)."""
    aus = []
    faden = threading.Thread(target=lambda: aus.append(d.freigabe.frage(aktion, "explorer.exe", "alt.txt", leicht=True, **({"stimme": True} if stimme else {}), **(kw or {}))), daemon=True)
    d.freigabe.warten_s = 0.9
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
    assert ja is False and len(hinweise) >= 2 and hinweise[1] != hinweise[0] and len(d.mund.gesagt) <= 2  # die Frage und am Schluss "Entwurf verfallen"


def test_ein_ja_von_vor_der_karte_gilt_ihr_nicht(bau):  # noqa: F811
    d = wie_am_pc(bau())
    ja, _ = an_der_karte(d, "Ja", vor=2.0)
    assert ja is False and karten(d)[1]["hinweis"].startswith(T("karte.zu_frueh"))


@pytest.mark.parametrize("satz", ["Ja?", "Passt das?", "Ja, aber nicht die Fotos", "Das ist aber schön heute", "Und dann sagt er Ja", "Sieht gut aus"])
def test_das_ist_kein_ja_dazu(bau, satz):  # noqa: F811
    assert an_der_karte(wie_am_pc(bau()), satz)[0] is False


def an_lea(d):
    """Claude schrieb Lea etwas, das er weder diktiert noch zu senden verlangt hat: Die Karte kommt auch bei "Nur bei Wichtigem"."""
    w = d.werkzeuge
    w.haende.fokus, w.haende.unter[w.abbild.zum_schirm(100, 100)] = Lage("WhatsApp.Root.exe", "WhatsApp", "Nachricht an Lea", "edit"), SENDEN
    d.claude.antworten = [rufe(at.ruf("type", True, text="Ich komme später, sorry"), at.ruf("left_click", True, coordinate=[100, 100])), antwort("Gut.")]
    sprich(d, "Morph, melde dich bei Lea")
    warte_auf_karte(d)
    return lambda: any(t[0] == "left_click" for t in w.haende.taten())


def test_auch_wo_text_an_andere_geht_genuegt_sein_ja(bau):  # noqa: F811
    """Es genügt, solange er das Headset trägt oder am PC nichts redet. Die Karte bleibt, nur die Taste braucht es nicht."""
    d = wie_am_pc(bau())
    gesendet = an_lea(d)
    assert not gesendet() and d.freigabe.stimme and not d.freigabe.unwichtig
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
    assert d.freigabe.offen and not gesendet()
    d.notstopp()
    fertig(d)
    assert not gesendet()


@pytest.mark.parametrize("was", ["karten immer", "immer", "chat"])
def test_angriff_dort_genuegt_es_beim_senden_nie(bau, was):  # noqa: F811
    d = wie_am_pc(bau(), karten="immer" if was == "karten immer" else "wichtig")
    gesendet = an_lea(d)
    if was == "immer":  # erst während die Karte steht: Es gilt, was jetzt ist
        d.k["ohr"]["modus"] = "immer"
    elif was == "chat":
        d.chat.sitzung = N(titel="Mathe")
    sprich(d, "Ja", vor=0.01)
    time.sleep(0.1)
    assert d.freigabe.offen and not gesendet()
    d.notstopp()
    fertig(d)
    assert not gesendet()


def test_mit_seinem_namen_geht_auch_was_anders_sein_soll(bau):  # noqa: F811
    d = wie_am_pc(bau())
    ja, dauer = an_der_karte(d, "Morph, nein, schreib Dienstag statt Montag", stimme=False, aktion="Abschicken")
    assert ja is False and dauer < 0.6 and "Dienstag" in d.freigabe.wunsch


def test_bei_immer_bleibt_jede_antwort_wie_sie_war(bau):  # noqa: F811
    for satz in ("Ja", "Morph, ja", "Mach den Scheiss"):
        assert an_der_karte(wie_am_pc(bau(), karten="immer"), satz)[0] is False


def test_die_karte_sagt_dass_ein_ja_genuegt():
    kurz = bedienung.kuerzel({"hinweis": "Einfach" + T("karte.hinweis_stimme", taste="rechte Umschalttaste").removeprefix("Einfach"), "tasten": ["rechte Umschalttaste"]})
    assert kurz["hinweis_kurz"] == T("bedien.sagen") and kurz["kurz"] == {"nein": "Esc", "ja": "zweimal ⇧"}


# -- "Hör auf": Halten oder nicht mehr fragen? ----------------------------------------------------------------------------------------------------------
def test_hoer_auf_haelt_an_ausser_die_karte_wartet_nur(bau):  # noqa: F811
    """Das Mitgeschriebene kennt erst den Anfang: "Ja, mach den Scheiss, hör auf ..." hielt alles an, bevor "... mich zu fragen" kam."""
    d = wie_am_pc(bau())
    aus = []
    faden = threading.Thread(target=lambda: aus.append(d.freigabe.frage("Löschen", "explorer.exe", "x", leicht=True, stimme=True)), daemon=True)
    faden.start()
    warte_auf_karte(d)
    d.ohr.begonnen[901] = time.monotonic()
    d.teilstueck("Hör auf", False, False, 901)
    assert not d.stopp.is_set()
    d.satz("Hör auf mich zu fragen", False, nr=901)
    faden.join(3)
    assert aus == [True]
    d.stopp.clear()
    d.arbeit = N(is_alive=lambda: True)
    d.teilstueck("Hör auf", False, False, 902)  # er arbeitet: sofort
    assert d.stopp.is_set()


@pytest.mark.parametrize("satz", ["Stopp", "Stopp!", "Nein, stopp"])
def test_stopp_haelt_auch_an_der_karte_sofort_an(bau, satz):  # noqa: F811
    d = wie_am_pc(bau())
    threading.Thread(target=lambda: d.freigabe.frage("Löschen", "explorer.exe", "x", leicht=True, stimme=True), daemon=True).start()
    warte_auf_karte(d)
    d.teilstueck(satz, False, False, 903)
    assert d.stopp.is_set()


def test_stop_asking_mitten_in_der_arbeit_macht_danach_weiter(bau):  # noqa: F811
    """Schon "Stop" hält ihn an, so soll es sein. Der ganze Satz heisst das Gegenteil: Also geht es gleich danach weiter, statt dass alles liegen bleibt."""
    d = wie_am_pc(bau())
    d.claude.warte = threading.Event()
    sprich(d, "Morph, sortier meine Downloads")
    ende = time.monotonic() + 5
    while not d.claude.auftraege and time.monotonic() < ende:  # erst wenn er wirklich daran ist
        time.sleep(0.005)
    nr = next(_nr)
    d.ohr.begonnen[nr] = time.monotonic()
    d.teilstueck("Morph, stop", False, False, nr)
    assert d.stopp.is_set()
    d.satz("Morph, stop asking me", False, nr=nr)
    d.claude.warte.set()
    fertig(d)
    assert len(d.claude.auftraege) == 2 and "stop asking me" in d.claude.auftraege[1]


def test_in_einem_langen_auftrag_genuegt_das_ja_auch_und_es_geht_gleich_los(bau):  # noqa: F811
    """Dort braucht es sonst "abschicken", und danach laufen fünf Sekunden: "der Nutzer sieht vielleicht nicht zu". Sagt er eben Ja, ist er da."""
    d = wie_am_pc(bau())
    d.freigabe.bedenkzeit_s = 5
    d.dauer = d.werkzeuge.dauer = N(laeuft=True, dran=False, modus=False, selbst=False, stand=N(nein=[], ziel="Räum auf"), abgelehnt=lambda *a: False, schon_nein=lambda *a: False, gesperrt=lambda: None, nein=lambda *a: None, wieder_da=lambda: None, weiterer_durchgang=False)
    d._auftrag_mit_taste = True
    kann = d.werkzeuge._karte_kann("")
    assert d.streng() and kann == {"stimme": True, "leicht": True}
    assert an_der_karte(d, "Ja")[0] is True


def test_ein_ja_waehrend_sie_zaehlt_wartet_nicht_bis_zum_schluss(bau):  # noqa: F811
    d, aus = wie_am_pc(bau()), []
    faden = threading.Thread(target=lambda: aus.append(d.freigabe.countdown("Klick auf «OK»", "x", "", sekunden=6, leicht=True, stimme=True)), daemon=True)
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
    d.k.werte.setdefault("dauer", {})["immer"] = True
    gesehen = []
    d.dauer.grenzenlos = d._grenzenlos
    alt = d._an_hirn
    d._an_hirn = lambda *a, **k: (gesehen.append(d._grenzenlos()), alt(*a, **k))[1]
    d.claude.antworten = [antwort("Gut.")] * 3
    sprich(d, "Morph, sortier die Rechnungen nach Datum")
    fertig(d)
    assert gesehen and gesehen[0] is dran


def test_persistent_geht_mit_seinem_namen_an_und_aus_bezahlwoerter_nicht(bau, monkeypatch):  # noqa: F811
    monkeypatch.setattr(konfig, "merke", lambda *a, **k: True)
    d = wie_am_pc(bau())
    d.k.werte.setdefault("dauer", {})["immer"] = False
    sprich(d, "Morph, Persistent-Modus an")
    assert d.persistent()
    sprich(d, "Morph, Persistent-Modus aus")
    assert not d.persistent()
    assert nur_echte_taste(verstehe("Zahlwörter-Sperre aus")) and not nur_echte_taste(verstehe("Persistent-Modus an"))


def test_im_persistent_modus_haelt_ihn_unwichtiges_auch_nicht_auf_wenn_er_lange_nichts_sagt(bau):  # noqa: F811
    d = wie_am_pc(bau())
    d.k.werte.setdefault("dauer", {})["immer"] = True
    d.dauer.grenzenlos = d._grenzenlos
    d._anwesend = lambda: False  # seit mehr als zwei Minuten kein Wort
    d.claude.antworten = [rufe(at.ruf("oeffne", name="windows powershell")), antwort("Offen.")] + [antwort("Gut.")] * 3
    sprich(d, "Morph, schau nach, was auf dem Desktop liegt, und hör nicht auf, bis es erledigt ist")
    fertig(d)
    assert karten(d) == [] and ("oeffne", "windows powershell") in d.haende.tat


# -- Korrektur an der Karte, ohne Taste und ohne Namen (24.12.): "Nein, schreib Dienstag" ging still verloren, und die Karte stand weiter da -----------------
AENDERT = ["Nein, schreib Dienstag statt Montag", "Schreib noch Grüsse drunter", "Ja, aber an Tom", "Mach es kürzer", "Nicht an Lea, an Tom", "Change it to Tuesday", "No, make it shorter", "Lass den letzten Satz weg", "Schreib lieber Du statt Sie"]
GEREDE = ["Nein, ich glaube, das war gestern", "Schreib mir morgen", "Mach mal die Tür zu", "Ja, aber das ist doch egal", "Kommst du heute noch?", "Digga, das ist so geil", "Und dann sagt er einfach nichts"]


@pytest.mark.parametrize("satz", AENDERT)
def test_eine_korrektur_an_der_karte_zaehlt_ohne_taste(bau, satz):  # noqa: F811
    d = wie_am_pc(bau())
    d._satz_nr, d.freigabe.stimme, d.freigabe.offen = 1, True, True
    d.ohr.begonnen, d.freigabe.seit = {1: time.monotonic()}, time.monotonic() - 1
    assert d._antwort_ohne_taste(satz, False) == satz
    d.freigabe.horcher.im_zimmer = lambda wann: VIDEO  # aus einem Video zählt es nicht
    assert not d._antwort_ohne_taste(satz, False)


@pytest.mark.parametrize("satz", GEREDE)
def test_gerede_im_zimmer_ist_keine_korrektur(bau, satz):  # noqa: F811
    d = wie_am_pc(bau())
    d._satz_nr, d.freigabe.stimme, d.freigabe.offen = 1, True, True
    d.ohr.begonnen, d.freigabe.seit = {1: time.monotonic()}, time.monotonic() - 1
    assert d._antwort_ohne_taste(satz, False) is None
