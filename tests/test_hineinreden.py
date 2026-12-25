"""Wie viel er redet, und dass er in kein Video hineinredet: Was zählt als Video (ton.py), was sagt er dann noch, und steht der Rest
lange genug da? Windows und die Stimme sind gespielt, die Uhr des Horchers ist gestellt."""
import json
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import einstellungen, konfig, texte, ton  # noqa: E402
from dirigent.gewohnheiten import Gewohnheiten  # noqa: E402
from dirigent.mund import Mund, rueckfrage, will_hoeren  # noqa: E402
from dirigent.satzstrom import Satzstrom  # noqa: E402
from dirigent.weiche import verstehe  # noqa: E402
from test_alltag import antwort, bau, fertig, karten  # noqa: E402,F401

ICH, BROWSER, DISCORD, MISCHPULT, SPOTIFY = 1, 8, 9, 12, 13
NAMEN = {ICH: "python.exe", BROWSER: "brave.exe", DISCORD: "Discord.exe", MISCHPULT: "voicemeeter.exe", SPOTIFY: "Spotify.exe"}


# -- Was zählt als Video? -----------------------------------------------------------------------------------------------------------------------
def hoert(*verlauf):
    """verlauf: (Sekunden, wer dabei zu hören ist), hintereinander. Gibt, was er danach meint, geschaut alle Viertelsekunden wie im Betrieb."""
    uhr = [100.0]
    h = ton.Horcher(None, lambda pid: NAMEN.get(pid, ""), lambda: [], lambda: {ICH}, (), lambda: uhr[0])
    for sekunden, wer in verlauf:
        for _ in range(round(sekunden / h.DAUERND_S)):
            davor, uhr[0] = uhr[0], uhr[0] + h.DAUERND_S
            h._stand.zaehle(set(wer), {ICH}, uhr[0], davor)
    return h.laeuft()


@pytest.mark.parametrize("verlauf, soll", [
    ([(3, [BROWSER])], ("laeuft", "brave.exe")),
    ([(3, [BROWSER]), (4, [])], ("laeuft", "brave.exe")), ([(3, [BROWSER]), (6, [])], ("", "")),  # eine Pause im Film; angehalten
    ([(3, [DISCORD]), (25, [])], ("laeuft", "discord.exe")),  # im Anruf überlegt jemand
    ([(1.2, [DISCORD]), (1, [])], ("", "")), ([(1.2, [DISCORD]), (5, []), (1.2, [DISCORD])], ("vielleicht", "discord.exe")),  # "Ping", und später noch einer
    ([(9, [0])], ("", "")), ([(9, [ICH])], ("", "")),  # ein Klang von Windows, seine eigene Stimme
    ([(9, [ICH, MISCHPULT]), (0.25, [MISCHPULT]), (1, [])], ("", "")),  # auch über ein Mischpult, das sie wiedergibt
    ([(9, [SPOTIFY])], ("", "")), ([(9, [SPOTIFY, BROWSER])], ("laeuft", "brave.exe")),  # in ein Lied darf er reden, in ein Video daneben nicht
    ([(3, [BROWSER]), (9, [ICH, BROWSER])], ("laeuft", "brave.exe")),  # redet er selbst, läuft das Video trotzdem
], ids=str)
def test_ein_video_ist_kein_klang(verlauf, soll):
    assert hoert(*verlauf) == soll


def test_weiss_er_es_nicht_redet_er_wie_immer():
    @contextmanager
    def kaputt():
        raise OSError("kein Ton")
        yield
    h = ton.Horcher(kaputt, NAMEN.get, lambda: [], lambda: {ICH})
    h._lauf(threading.Event(), h._stand)
    assert h.laeuft() == ("", "") and "kein Ton" in h.fehler


# -- Die anderen leiser, und wieder genau so laut -----------------------------------------------------------------------------------------------
class Mischer:
    """Die Lautstärke je Audiositzung, wie Windows sie führt."""
    def __init__(self, **wer): self.wer, self.verlauf = {f"{k}|1%b{pid}": [pid, w, True] for k, (pid, w) in wer.items()}, []

    @contextmanager
    def __call__(self):
        def setze(werte):
            for k, w in werte.items():
                self.wer[k][1] = w
            self.verlauf.append({k: round(v[1], 3) for k, v in self.wer.items()})
        yield lambda: {k: tuple(v) for k, v in self.wer.items()}, setze

    def laut(self): return [round(v[1], 3) for v in self.wer.values()]


def leiser(m, tmp_path):
    uhr = [0.0]
    x = ton.Leiser(m, lambda pid: NAMEN.get(pid, ""), lambda: {ICH}, tmp_path / "leiser.json", schlafe=lambda s: (uhr.__setitem__(0, uhr[0] + s), time.sleep(0.001)), uhr=lambda: uhr[0])
    x.melde = lambda f: pytest.fail(f)
    return x


def bis(bedingung, s=3.0):
    ende = time.monotonic() + s
    while not bedingung() and time.monotonic() < ende:
        time.sleep(0.002)
    assert bedingung()


def test_das_video_wird_leiser_und_wieder_laut_ein_anruf_nie(tmp_path):
    m = Mischer(video=(BROWSER, 0.8), anruf=(DISCORD, 1.0), ich=(ICH, 1.0))
    x = leiser(m, tmp_path)
    x(True)
    bis(lambda: m.laut() == [0.24, 1.0, 1.0])
    assert json.loads((tmp_path / "leiser.json").read_text())  # stürzte er jetzt ab, wüsste er es beim nächsten Start
    x(False)
    bis(lambda: x._faden is None)
    assert m.laut() == [0.8, 1.0, 1.0] and not (tmp_path / "leiser.json").exists()


def test_stellt_der_nutzer_selbst_leiser_bleibt_es_dabei(tmp_path):
    m = Mischer(video=(BROWSER, 0.8))
    x = leiser(m, tmp_path)
    x(True)
    bis(lambda: m.laut() == [0.24])
    m.wer["video|1%b8"][1] = 0.1
    x(False)
    bis(lambda: x._faden is None)
    assert m.laut() == [0.1]


def test_nach_einem_absturz_bleibt_kein_video_leise(tmp_path):
    (tmp_path / "leiser.json").write_text(json.dumps({"video|1%b77": [0.8, 0.24], "weg|1%b5": [1.0, 0.3]}), encoding="utf-8")
    m = Mischer(video=(BROWSER, 0.24))  # der Browser wurde inzwischen auch neu gestartet
    leiser(m, tmp_path)._heile()
    assert m.laut() == [0.8] and list(json.loads((tmp_path / "leiser.json").read_text())) == ["weg|1%b5"]  # was gerade nicht läuft, holt er später nach


# -- Fragt er etwas? ------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, will", [
    ("Was läuft da gerade?", True), ("wie spät ist es", True), ("Kannst du mir das erklären?", True), ("Und in Zürich?", True), ("Öffne die Mail und sag mir, wer das ist", True), ("Lies mir das vor", True), ("What time is it", True),
    ("Kannst du Spotify öffnen?", False), ("Mach das Licht aus, okay?", False), ("Schreib Tim: Kommst du morgen?", False), ("Leg die Fenster nebeneinander", False), ("Räum den Desktop auf", False), ("Can you open Chrome?", False)])
def test_will_er_die_antwort_hoeren(satz, will):
    assert will_hoeren(satz) is will


def test_rueckfrage_oder_vorschlag():
    assert rueckfrage("Welchen Ordner meinen Sie?") and rueckfrage("Ich sehe zwei Lukas. Welchen meinen Sie?") and rueckfrage("Soll ich die alte Datei überschreiben?")
    assert not rueckfrage("Erledigt. Soll ich auch noch die Downloads aufräumen?") and not rueckfrage("Die Dateien sind sortiert.")


# -- Im Hauptprogramm, mit des Nutzers Einstellung: ohne Taste mit Namen, Karten nur bei Wichtigem, Opus ------------------------------------------------
@pytest.fixture
def programm(bau, monkeypatch):  # noqa: F811
    monkeypatch.setattr("dirigent.mund.GEZEIGT_S", 0.01)

    def neu(klingt="", **mund):
        d = bau(opus=True)
        d.k["freigabe"].update(karten="wichtig", countdown_nur_mit_taste=False, einstellungen_nur_mit_taste=False)
        d.k["mund"].update(mund)
        m = d.mund = d.werkzeuge.mund = d.freigabe.mund = Mund("", None, None, an=konfig.redet(d.k) != "nichts")
        d.klingt, d.laut, d.leiser = [klingt], [], []
        m._ton = lambda satz: ("ton", 1)
        m._spiele = lambda ton_, rate, runde, beginnt=lambda: None: (d.laut.append(m._klang[-1][1]), beginnt())
        d.buehne.lebt, d.buehne.fehlt = lambda: True, lambda: False
        d.werkzeuge.als, d.gewohnheiten, d.ohr = d.als, Gewohnheiten(None), N(zuhoeren=threading.Event(), begonnen={}, ins_wort=(), hallt=lambda: False, redet=lambda: False, taub=lambda: False)
        d.freigabe.horcher = N(im_zimmer=lambda wann: ("still", ""), seit=lambda wann: ("still", ""), nur_im_headset=lambda wann: True)
        d.mund_anschliessen()
        if konfig.nicht_hineinreden(d.k):
            m.horcher, m.leiser = N(laeuft=lambda: (d.klingt[0], "brave.exe")), d.leiser.append
        d.strom = d.hirn.strom = Satzstrom(d._claude_sagt)
        d.strom.vorbereite = d._ton_vorab
        d.ja_ohne_taste_stellen = lambda: None  # hier gibt es kein Windows

        def ruf(satz, *antworten):
            d.laut.clear(), d.leiser.clear(), d.buehne.post.clear()
            d.claude.antworten = [at.antwort(at.text(a)) if isinstance(a, str) else a for a in antworten]
            d._satz_nr = (getattr(d, "_satz_nr", None) or 0) + 1
            d.ohr.begonnen[d._satz_nr] = time.monotonic()
            d.satz(f"Morph, {satz}", False)
            fertig(d)
            bis(lambda: not m.spricht.is_set())
            return d.laut, [p["text"] for p in d.buehne.post if p["art"] == "sage" and p.get("lesen")]
        d.ruf = ruf
        return d
    return neu


def test_laeuft_ein_video_steht_das_ergebnis_nur_da(programm):
    d = programm("laeuft")
    assert d.ruf("sortier die Fotos nach Jahr", "Die Fotos liegen jetzt in vier Ordnern. Soll ich die Downloads auch noch machen?") == ([], ["Die Fotos liegen jetzt in vier Ordnern. Soll ich die Downloads auch noch machen?"])
    assert d.ruf("öffne Spotify")[0] == [] and d.leiser == []
    d.klingt[0] = ""  # das Video ist zu Ende
    assert d.ruf("sortier die Fotos nach Jahr", "Die Fotos liegen jetzt in vier Ordnern.") == (["Die Fotos liegen jetzt in vier Ordnern."], [])


def test_was_er_fragt_hoert_er_auch_neben_dem_video(programm):
    d = programm("laeuft")
    assert d.ruf("wer spricht da eigentlich?", "Das ist Donald Knuth.") == (["Das ist Donald Knuth."], []) and d.leiser == [True, False]
    assert d.ruf("schick das an Lukas", "Ich sehe zwei Lukas. Welchen meinen Sie?")[0]  # ohne seine Antwort geht es nicht weiter
    d._auftrag_gefragt = time.monotonic() - 600  # er fragte vor zehn Minuten und schaut längst etwas anderes
    assert d._wozu_auftrag("Das ist Donald Knuth.") == "ergebnis"


def test_eine_karte_hoert_er_ihr_nein_nicht(programm):
    d = programm("laeuft")
    threading.Timer(0.2, lambda: d.freigabe_post.put(("nein", True, 0))).start()
    assert d.freigabe.frage("Abschicken", "An: Tim", "Bis morgen", leicht=True) is False
    bis(lambda: not d.mund.spricht.is_set())
    assert len(d.laut) == 1 and karten(d)
    d.freigabe.offen = True
    assert d._wofuer(texte.T("karte.verworfen")) == "nebenbei" and d._wofuer(texte.T("karte.halten", taste="x")) == "karte"


def test_ein_ping_haelt_ihn_kurz_auf_ein_beginnendes_video_ganz(programm):
    d = programm("vielleicht")
    threading.Timer(0.15, lambda: d.klingt.__setitem__(0, "")).start()
    assert d.ruf("leg die Fenster ordentlich hin", "Sie liegen nebeneinander.") == (["Sie liegen nebeneinander."], [])
    d.klingt[0] = "vielleicht"
    threading.Timer(0.15, lambda: d.klingt.__setitem__(0, "laeuft")).start()
    assert d.ruf("spiel das nächste Video ab", "Es läuft, Teil zwei.") == ([], ["Es läuft, Teil zwei."])


def test_wenig_reden_sagt_ergebnisse_und_schreibt_den_rest(programm):
    d = programm(redet="wenig")
    assert d.ruf("sortier die Fotos", "Vier Ordner, nach Jahr.")[0] == ["Vier Ordner, nach Jahr."]
    assert "Wenig reden" in d.ohnemodi.text()  # das erfährt Claude, und nur dann
    assert d.ruf("sprich langsamer") == ([], [texte.T("stimme.langsamer")])
    assert d.ruf("welches Modell nutzt du?")[0]
    d.ruf("red wieder normal")
    assert konfig.redet(d.k) == konfig.redet(konfig.lies(konfig.WURZEL)) == "normal" and "Wenig reden" not in d.ohnemodi.text()


def test_im_fokus_redet_er_von_selbst_wenig_und_was_er_versprach_hoert_man(programm):
    from dirigent.zuschauen import Zuschauer
    d = programm()
    an = [True]
    d.addons = N(fokus=lambda: an[0], auftrag_ende=lambda *a: None, gerade=lambda: [])
    d.redet_er = lambda: False
    assert d.ruf("sprich langsamer") == ([], [texte.T("stimme.langsamer")]) and d.ruf("welches Modell nutzt du?")[0]
    z = Zuschauer(d)
    z._sage("Der Download ist fertig.", "de")
    z._rede()
    bis(lambda: "Der Download ist fertig." in d.laut)
    an[0] = False
    assert d.ruf("sprich schneller")[0]


def test_gar_nicht_heisst_nur_lesen_und_danach_wieder_wie_vorher(programm):
    d = programm(redet="wenig")
    konfig.merke(konfig.WURZEL / "einstellungen.toml", "mund", "redet", "wenig")
    d.ruf("Stimme aus")
    assert konfig.redet(konfig.lies(konfig.WURZEL)) == "nichts" and d.ruf("wer spricht da?", "Das ist Donald Knuth.") == ([], ["Das ist Donald Knuth."])
    d.ruf("Stimme an")
    assert konfig.redet(konfig.lies(konfig.WURZEL)) == "wenig"


def test_ausgeschaltet_redet_er_hinein_wie_frueher(programm):
    d = programm("laeuft", nicht_hineinreden=False)
    assert d.ruf("sortier die Fotos", "Vier Ordner.") == (["Vier Ordner."], [])


def test_saetze_einer_antwort_stehen_zusammen_ein_neuer_auftrag_beginnt_neu(programm):
    d = programm("laeuft")
    d._auftrag_seit = 5.0
    for satz in ("Der erste Ordner ist fertig.", "Der zweite auch."):
        d._lesen(satz, "ergebnis")
    d._auftrag_seit = 9.0
    d._lesen("Chrome ist offen.", "ergebnis")
    assert [p["text"] for p in d.buehne.post if p.get("lesen")] == ["Der erste Ordner ist fertig.", "Der erste Ordner ist fertig. Der zweite auch.", "Chrome ist offen."]


def test_ein_fehler_bleibt_rot(programm):
    d = programm("laeuft")
    d._ende_zeigen("fehler", "Das Fenster ist weg.")
    bis(lambda: not d.mund.spricht.is_set())
    assert d.laut == [] and [p for p in d.buehne.post if p.get("lesen")] == [{"art": "sage", "text": "Das Fenster ist weg.", "rot": True, "lesen": True}]


# -- Einstellen ---------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, teile", [
    ("Red nicht so viel", ("an",)), ("Red wieder normal", ("aus",)), ("Red nicht rein, wenn ein Video läuft", ("nicht_hinein",)), ("Laber nicht in meine Videos rein", ("nicht_hinein",)), ("Wenn ich Musik höre, sei still", ("nicht_hinein",)),
    ("Don't talk over my videos", ("nicht_hinein",)), ("Du kannst ruhig wieder in Videos reinreden", ("hinein",)), ("Talk over videos too", ("hinein",))])
def test_in_eigenen_worten(satz, teile):
    b = verstehe(satz)
    assert (b.art, b.teile) == ("knapp", teile)


def test_eine_einstellung_mit_drei_werten_auch_wenn_er_nicht_laeuft(bau):  # noqa: F811
    for wert in ("wenig", "nichts", "normal"):
        einstellungen.nur_datei({}, "mund.redet", wert)
        assert einstellungen.jetzt(konfig.lies(konfig.WURZEL).werte)["mund.redet"] == wert
    assert konfig.nicht_hineinreden({}) and konfig.redet({}) == "normal"  # eine ältere Datei ohne diese Zeilen


def test_mitgehoert_wird_nur_wenn_es_jemand_braucht(bau, monkeypatch):  # noqa: F811
    """Ausgeschaltet kostet es nichts: kein Faden, kein Horcher. Und am Ja ohne Taste ändert die neue Einstellung nichts."""
    from dirigent import uia
    monkeypatch.setattr(konfig, "datenordner", lambda: konfig.WURZEL)
    d = bau()
    for (still, karten_, mit_namen), (hinein, ja) in {(False, "immer", False): (False, False), (True, "immer", False): (True, False), (True, "wichtig", False): (True, True), (False, "wichtig", False): (False, True)}.items():
        d.k["mund"]["nicht_hineinreden"], d.k["freigabe"]["karten"], d.k["freigabe"]["ja_ohne_taste"] = still, karten_, mit_namen
        d.ja_ohne_taste_stellen()
        assert (getattr(d.mund, "horcher", None) is not None, d.freigabe.horcher is not None) == (hinein, ja)
        assert d._horcher is None or d._horcher._dauernd is not None and d._horcher.eigene() == uia.EIGENE_PIDS | uia.APP_PIDS
        assert d._horcher is not None or not hinein and not ja
    d.k["mund"]["nicht_hineinreden"], d.k["freigabe"]["karten"] = False, "immer"
    d.ja_ohne_taste_stellen()
    assert d._horcher is None and d.mund.leiser is None


def test_im_vollbild_steht_eine_kurze_antwort_nur_da(programm):
    """24.12.: Mitten im Film gefragt, redete er hinein. Eine kurze Angabe liest man schneller, eine lange Erklärung will man hören."""
    d = programm("laeuft")
    d.w.vollbild = lambda: True
    assert d.ruf("wer spricht da eigentlich?", "Das ist Donald Knuth.") == ([], ["Das ist Donald Knuth."])
    lang = "Das ist Donald Knuth, er erklärt gerade, warum man Algorithmen am besten zuerst in Worten aufschreibt, bevor man sie programmiert."
    assert " ".join(d.ruf("wer spricht da eigentlich?", lang)[0]) == lang
    assert d.ruf("schick das an Lukas", "Welchen Lukas meinen Sie?")[0]  # ohne seine Antwort geht es nicht weiter
    d.klingt[0] = ""  # angehalten: Dann redet er wie immer
    assert d.ruf("wer spricht da eigentlich?", "Das ist Donald Knuth.")[0]
