"""Knöpfe ohne Namen, gegen nachgebaute Programme (programme.py): uia.py läuft dabei selbst, bis hinunter zu den Aufrufen von Windows."""
import re
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
import programme as pr  # noqa: E402
from morph.desktop import buttons, uia  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

R = configuration.read().rules


class Augen(at.Augen):
    """Wie eyes.Eyes: lupe gibt es wirklich."""
    def __init__(self):
        super().__init__(((0, 0, 2000, 1400),))
        self.unter = []

    def magnify(self, abbild, kaesten):
        self.unter = kaesten
        return b"\xff\xd8lupe"


class Pc(at.Haende):
    """Die Hände wie im Hauptprogramm: Sehen über uia.py, Klicken trifft das nachgebaute Programm."""
    def __init__(self, windows):
        super().__init__()
        self.windows = windows
        for name in ("target_at", "front_target", "target_in_focus", "search", "survey", "elements", "button_at", "wake"):
            setattr(self, name, getattr(uia, name))
        self.trifft = []

    def working_window(self, punkt=None): return (self.windows.vorn.hwnd, *self.windows.vorn.fenster)

    def click(self, x, y, art, tasten):
        super().click(x, y, art, tasten)
        p = self.windows.vorn.innen or self.windows.vorn
        d = self.windows.innerstes(p.ganz, x, y)
        self.trifft.append(d)
        if d.toggle is not None:
            d.toggle = not d.toggle

    def keys(self): return [t[1] for t in self.tat if t[0] == "taste"]


@pytest.fixture
def bau(monkeypatch):
    def bauen(programm, satz="", ja=False, **mehr):
        win = pr.Windows(monkeypatch, programm, **mehr)
        w = Toolbox(Pc(win), Augen(), at.Buehne(), at.Mund(), at.Freigabe(ja), R, EventLog(None), at.stoppknopf())
        w.new_image()
        if satz:
            w.said.append(satz)
        return w
    return bauen


def antwort(w, werkzeug, /, **eingabe):
    e = w.run_round([at.ruf(werkzeug, **eingabe)])[0]
    inhalt = e["content"]
    return " ".join(b.get("text", "[Bild]") for b in inhalt) if isinstance(inhalt, list) else inhalt


# -- der Fehler, den der Nutzer sah --------------------------------------------------------------------------------------------------------
def element_fuer_element(monkeypatch):
    """Wie elemente() bis 0.9.0 arbeitete: jedes einzeln, höchstens 1.2 s, 150 Stück und Tiefe 25. Die Uhr ist gestellt."""
    t = [0.0]
    monkeypatch.setattr(uia, "time", N(monotonic=lambda: t[0], perf_counter=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + s)))
    monkeypatch.setattr(uia, "survey", lambda *a: None)
    return uia.elements(150, 1.2)


def test_frueher_fehlte_der_knopf_in_der_liste(bau, monkeypatch):
    bau(pr.discord())
    assert "Stummschalten" in [e.name for e in uia.elements()]
    assert "Stummschalten" not in [e.name for e in element_fuer_element(monkeypatch)]


def test_entmute_mich_in_discord_beim_ersten_mal(bau):
    """Der Knopf heisst "Stummschalten" und ist an. Kein Bild dazwischen, keine Karte, und die Antwort sagt, was jetzt gilt."""
    w = bau(pr.discord(stumm=True), "Entmute mich in Discord")
    text = antwort(w, "klick_element", name="Entmuten")
    assert [d.Name for d in w.hands.trifft] == ["Stummschalten"] and w.hands.trifft[0].toggle is False and w.approval_card.fragen == [] == w.approval_card.countdowns
    assert "OK: button 'Stummschalten'" in text and "«Entmuten» ist hier «Stummschalten»" in text and "Vorher stumm, jetzt nicht stumm" in text


@pytest.mark.parametrize("stumm, satz, name, klickt", [
    (True, "Mute mich", "Mute", False), (False, "Mute mich", "Mute", True), (False, "Entmute mich", "Unmute", False), (True, "Entmute mich", "Stummschalten", True),
    (True, "Schalte mich bitte stumm", "Stummschalten", False),  # Claude nennt genau die Aufschrift, aber der Satz sagt, was gelten soll
    (True, "Klick auf Stummschalten", "Stummschalten", False), (True, "Klick da unten links", "Stummschalten", True), (True, "", "Mikrofon", True)])
def test_nie_in_die_falsche_richtung(bau, stumm, satz, name, klickt):
    """Wer "Mute mich" sagt und schon stumm ist, wäre nach einem Klick für alle zu hören."""
    w = bau(pr.discord(stumm=stumm), satz)
    text = antwort(w, "klick_element", name=name)
    assert bool(w.hands.trifft) is klickt and ("schon so" in text) is not klickt


def test_nennt_discord_seine_knoepfe_nicht_nimmt_er_das_tastenkuerzel(bau):
    w = bau(pr.discord(namen=False), "Entmute mich in Discord")
    text = antwort(w, "klick_element", name="Entmuten")
    assert w.hands.keys() == ["ctrl+shift+m"] and w.hands.trifft == [] and "Tastenkürzel ctrl+shift+m" in text and "zeigt das Bild" in text and text.endswith("[Bild]")


def test_sonst_sieht_claude_die_symbole_vergroessert_und_waehlt_eines(bau):
    """Danach weiss er es für dieses Programm: Beim nächsten Mal klickt er gleich, auch nach einem Neustart."""
    w = bau(pr.discord(namen=False), "Öffne die Einstellungen von Discord", ja=True)  # in einem Chat fragt der Pförtner bei einem Knopf ohne Namen weiterhin
    e = w.run_round([at.ruf("klick_element", name="Einstellungen"), at.ruf("type", True, text="Hallo")])
    text = e[0]["content"][0]["text"]
    assert "Nicht geklickt" in text and "«Einstellungen» ist nicht da" in text and "vergrössert" in text and e[1]["is_error"] and [b["type"] for b in e[0]["content"]] == ["text", "image", "image"]
    zahnrad = next(n for n, k in w.eyes.unter if k == (290, 1330, 322, 1362))
    assert w.hands.trifft == []
    w._stuck = None
    antwort(w, "klick_element", nummer=int(zahnrad))
    assert w.hands.trifft[0].kasten == (290, 1330, 322, 1362)
    w.hide_work()
    antwort(w, "klick_element", name="Zahnrad")  # dasselbe mit einem anderen Wort
    assert [d.kasten for d in w.hands.trifft] == [(290, 1330, 322, 1362)] * 2


def test_die_taste_die_claude_selbst_fand_merkt_er_sich(bau):
    """So ging es am 22.12. in Discord: Knopf nicht gefunden, dann das Tastenkürzel. In einem Programm, dessen Kürzel er nicht kennt, lernt er es so."""
    p = pr.discord(namen=False)
    p.process = "Mumble.exe"
    w = bau(p, "Entmute mich")
    assert "Nicht geklickt" in antwort(w, "klick_element", name="Entmuten")
    w._stuck = None
    w.run_round([at.ruf("key", True, text="ctrl+shift+j")])
    w.hide_work()
    text = antwort(w, "klick_element", name="Mute")
    assert w.hands.keys() == ["ctrl+shift+j"] * 2 and "wie letztes Mal" in text


# -- was Windows anders macht ----------------------------------------------------------------------------------------------------------
def test_discord_baut_seinen_baum_erst_wenn_jemand_fragt(bau):
    """Beim ersten Klick nannte Windows eine namenlose Hülle: Es kam eine Karte, und nach dem Ja "ein anderes Ziel an dieser Stelle" (Protokoll 21.12. 14:41 und 22:01)."""
    w = bau(pr.discord(schlaeft=0.12))
    x, y = w.view.to_image(1000, 1345)
    e = w.run_round([at.ruf("left_click", True, coordinate=[x, y])])[0]
    assert not e.get("is_error") and [d.Name for d in w.hands.trifft] == ["Nachricht an @nora_dragon"] and w.approval_card.fragen == [] == w.approval_card.countdowns


@pytest.mark.parametrize("wo, name", [((1000, 1345), "Nachricht an @nora_dragon"), ((226, 1346), "Stummschalten")])
def test_an_jeder_neuen_stelle_nennt_discord_zuerst_nur_eine_huelle(bau, wo, name):
    """Am 23.12. um 11:51 zweimal: `elemente`, ein Klick daneben, Countdown auf einen Knopf ohne Namen, danach "ein anderes Ziel an dieser Stelle", und nichts geschah."""
    w = bau(pr.discord(nebenher=0.03), ja=True)
    antwort(w, "elemente")
    time.sleep(uia.WAKE_UP_S + 0.05)  # das Fenster ist längst wach
    for _ in range(2):
        e = w.run_round([at.ruf("left_click", True, coordinate=list(w.view.to_image(*wo)))])[0]
        assert not e.get("is_error") and w.hands.trifft[-1].Name == name and w.approval_card.fragen == [] == w.approval_card.countdowns
        uia.target_at(100, 300)  # dazwischen sieht er anderswo hin: Danach fängt Chromium an der alten Stelle wieder von vorn an


def test_nur_der_erste_klick_wartet_auf_den_baum(bau):
    """Eine Stelle, die wirklich keinen Namen hat, kostet danach keine Wartezeit mehr: Der gewöhnliche Klick bleibt so schnell, wie er war."""
    w = bau(pr.discord())
    leer = (1000, 1305)  # zwischen Chat und Textfeld
    uia.target_at(*leer)
    n, t = w.hands.windows.gezaehlt["Punkt"], time.perf_counter()
    assert uia.target_at(*leer).role == "group" and time.perf_counter() - t < 0.04 and w.hands.windows.gezaehlt["Punkt"] == n + 1


def test_ein_klick_beim_genauen_namen_fragt_nur_wie_bisher(bau):
    w = bau(pr.paint())
    assert antwort(w, "klick_element", name="Füllen").startswith("OK: button 'Füllen'")
    assert "FindAllBuildCache" not in w.hands.windows.gezaehlt


def test_wecken_waehrend_er_spricht(bau):
    w = bau(pr.discord(schlaeft=0.1))
    t = time.perf_counter()
    w._wake()
    assert time.perf_counter() - t < 0.05 and w.hands.windows.vorn.hwnd in uia._awake
    time.sleep(0.15)
    assert uia.target_at(1000, 1345).element == "Nachricht an @nora_dragon"


@pytest.mark.parametrize("prozess, titel", [("chrome.exe", "PostFinance - Google Chrome"), ("Bitwarden.exe", "Bitwarden")])
def test_ein_gesperrtes_fenster_weckt_er_nicht(bau, prozess, titel):
    p = pr.discord()
    p.process, p.title = prozess, titel
    w = bau(p)
    w._wake()
    assert uia._awake == {} and "gesperrt" in antwort(w, "klick_element", name="Mute") and "gesperrt" in antwort(w, "elemente", suche="Mute") and p.gefragt_seit is None


def test_whatsapp_nennt_von_aussen_nichts(bau):
    w = bau(pr.whatsapp())
    liste = antwort(w, "elemente")
    assert "'Neuer Chat'" in liste and "'Sprachanruf'" in liste
    antwort(w, "klick_element", name="Büroklammer")
    assert [d.Name for d in w.hands.trifft] == ["Anhängen"]


def test_der_sendeknopf_ohne_namen_bleibt_beim_pfoertner(bau):
    """Er findet ihn an seiner Kennung. Senden fragt trotzdem, und die Karte wartet."""
    w = bau(pr.whatsapp(), "Klick auf den Papierflieger")
    antwort(w, "klick_element", name="Papierflieger")
    assert len(w.approval_card.fragen) + len(w.approval_card.countdowns) == 1 and w.hands.trifft == []


@pytest.mark.parametrize("programm, gesucht", [(lambda: pr.discord(namen=False), "Einstellungen"), (pr.whatsapp, "Emoji"), (pr.discord, "Modell wählen")])
def test_findet_er_einen_knopf_nicht_sagt_er_genau_das(bau, programm, gesucht):
    """Er suchte einen Knopf, fand ihn nicht, und auf der Karte stand dann nur etwas vom Abschicken. Jetzt steht dort zuerst, was er nicht findet, und Claude soll es ihm auch so sagen."""
    w = bau(programm(), f"Klick auf {gesucht}")
    text = antwort(w, "klick_element", name=gesucht)
    assert f"«{gesucht}» ist nicht da" in text and "sagen Sie ihm genau das" in text and w.hands.trifft == []
    w._stuck = None
    nr = next(i for i, e in enumerate(w.elements) if not buttons.has_word(e.name))
    antwort(w, "klick_element", nummer=nr)
    (aktion, _, inhalt), = w.approval_card.fragen
    assert aktion.startswith("Klick ") and inhalt.startswith(f"Den Knopf «{gesucht}» finde ich nicht. Windows nennt den Knopf hier nicht, darum frage ich.") and "könnte ein Klick es abschicken" in inhalt  # die Warnung bleibt


def test_auch_beim_klick_auf_eine_stelle_und_nur_direkt_nach_der_suche(bau):
    def karte_nach(*davor):
        w = bau(pr.discord(namen=False), "Öffne die Einstellungen")
        antwort(w, "klick_element", name="Einst«ell»ungen")
        w._stuck = None
        for name, eingabe in davor:
            antwort(w, name, **eingabe)
        w.approval_card.fragen.clear()
        antwort(w, "left_click", coordinate=[306, 1346])
        return w.approval_card.fragen[0][2]
    assert karte_nach().startswith("Den Knopf «Einst‹ell›ungen» finde ich nicht. Windows nennt") and karte_nach(("elemente", {})).startswith("Den Knopf")  # nachsehen zählt nicht als etwas anderes
    assert karte_nach(("key", {"text": "Escape"})).startswith("Windows nennt den Knopf hier nicht")  # inzwischen tat er etwas anderes: Was er davor suchte, gehört nicht mehr hierher


@pytest.mark.parametrize("name, kasten", [("Pipette", (390, 70, 422, 102)), ("Radierer", (310, 110, 342, 142)), ("Farbeimer", (350, 70, 382, 102)), ("Red", (750, 70, 782, 102)), ("Schliessen", (1960, 0, 2000, 30))])
def test_paint_findet_werkzeuge_und_farben(bau, name, kasten):
    """Tooltip, Kennung (auch wenn als Name nur das Zeichen einer Symbolschrift dasteht), ein anderes Wort, die andere Sprache, Schweizer Schreibung."""
    w = bau(pr.paint())
    antwort(w, "klick_element", name=name)
    assert [d.kasten for d in w.hands.trifft] == [kasten]


def test_paint_ohne_jeden_hinweis_kommt_unter_die_lupe(bau):
    w = bau(pr.paint())
    text = antwort(w, "klick_element", name="Formen")
    assert "Nicht geklickt" in text and [k for _, k in w.eyes.unter] == [(310, 110, 342, 142), (430, 70, 462, 102)]  # nur, was wirklich keinen Namen hat
    zeile = next(z for z in antwort(w, "elemente").splitlines() if "(431" in z or "ohne Namen" in z and "eraser" not in z)
    assert "rechts von" in zeile and "in 'Tools'" in zeile


def test_explorer(bau):
    w = bau(pr.explorer())
    antwort(w, "klick_element", name="Drei Punkte")
    assert [d.Name for d in w.hands.trifft] == ["Mehr"]
    text = antwort(w, "klick_element", name="Umbenennen")  # ausgegraut: nie über einen Umweg
    assert "ausgegraut" in text and w.hands.keys() == []
    w._stuck = None
    antwort(w, "klick_element", name="Neuer Ordner")
    assert w.hands.keys() == ["ctrl+shift+n"]


@pytest.mark.parametrize("alt", [False, True])
def test_ein_aelteres_windows_kennt_nicht_jede_eigenschaft(bau, alt):
    w = bau(pr.explorer(), alt=alt)
    mehr = next(e for e in uia.survey() if e.name == "Mehr")
    assert mehr.help_text == ("" if alt else "Weitere Optionen") and mehr.group == "Befehlsleiste" and mehr.toggle is None  # meldet Windows doch einen Wert, zählt er nicht
    assert w.hands.windows.gezaehlt["FindAllBuildCache"] == 1  # ein einziger Gang ins fremde Programm


def test_was_inzwischen_weg_ist_stoert_nicht(bau):
    p = pr.paint()
    bau(p)
    p.finde("Bleistift").weg = True
    assert "Füllen" in [e.name for e in uia.survey()] and "Bleistift" not in [e.name for e in uia.survey()]


def test_haengt_das_programm_wartet_er_nicht_ewig(bau):
    p = pr.paint()
    bau(p)
    p.haengt = threading.Event()
    try:
        t = time.perf_counter()
        assert uia.survey(0.1) is None and uia.survey(0.1) is None and time.perf_counter() - t < 0.3  # und stellt keinen zweiten Aufruf dazu
        assert "Füllen" in [e.name for e in uia.elements()]  # dann eben einzeln
    finally:
        p.haengt.set()


def test_nennt_ein_programm_nie_etwas_wartet_er_nur_einmal_darauf(bau, monkeypatch):
    """Spotify nannte am 21.12. an jeder Stelle nur sein Fenster. Dann bleiben die Ränder des Fensters vergrössert, und kein zweites Warten."""
    monkeypatch.setattr(uia, "GROW_S", 0.3)
    w = bau(pr.Programm(3, "Spotify.exe", "Spotify Premium", pr.Ding("pane", "Spotify Premium", (0, 0, 2000, 1400)), framework="Chrome", klasse="Chrome_WidgetWin_1"))
    assert uia.survey() == []
    t = time.perf_counter()
    assert uia.survey() == [] and time.perf_counter() - t < 0.1
    text = antwort(w, "klick_element", name="Herz")
    assert [n for n, _ in w.eyes.unter] == ["oben links", "oben rechts", "unten links", "unten rechts"] and "Ränder des Fensters" in text and "left_click" in text
    w._stuck = None
    antwort(w, "klick_element", name="Nächster Titel")
    assert w.hands.keys() == ["ctrl+right"]


def test_ein_menue_ist_ein_eigenes_fenster_und_kommt_zuerst(bau, monkeypatch):
    p = pr.paint()
    w = bau(p)
    menue = pr.Programm(50, "mspaint.exe", "", pr.Ding("menu", "", (60, 60, 300, 200), pr.Ding("menuitem", "Größe ändern", (60, 60, 300, 90))), kasten=(60, 60, 300, 200))
    menue.windows = w.hands.windows
    w.hands.windows.programme.append(menue)
    w.hands.windows.menues = [50]
    assert uia.survey()[0].name == "Größe ändern"


# -- der Pförtner -------------------------------------------------------------------------------------------------------------------
def test_der_tooltip_zaehlt_fuer_den_pfoertner_wie_ein_name(bau):
    p = pr.discord()
    knopf = next(d for d in p.ganz.alle() if d.kasten == (1910, 1320, 1950, 1360))
    bau(p)
    assert uia.target_at(1930, 1340).element == ""
    knopf.beschreibung = "Nachricht senden"
    assert uia.target_at(1930, 1340).element == "Nachricht senden"
    knopf.beschreibung, knopf.kennung = "", "send-message-button"
    lage = uia.target_at(1930, 1340)
    assert lage.element == "" and lage.visible == "send"  # eine Kennung macht nur strenger
    knopf.kennung = "emoji-button"
    assert uia.target_at(1930, 1340).visible == ""  # und nie lockerer


@pytest.mark.parametrize("gemeint, fragt", [("Senden", True), ("Bezahlen", True), ("Löschen", True), ("Radierer", False)])
def test_was_claude_sucht_macht_den_pfoertner_nur_strenger(bau, gemeint, fragt):
    """Ein Knopf ohne Namen in Paint ging bisher ohne Karte. Sucht Claude aber "Senden", gilt das Wort."""
    w = bau(pr.paint())
    antwort(w, "elemente")
    nr = next(i for i, e in enumerate(w.elements) if e.rect == (430, 70, 462, 102))
    e = w.run_round([at.ruf("klick_element", nummer=nr, name=gemeint)])[0]
    assert bool(e.get("is_error")) is fragt and bool(w.hands.trifft) is not fragt


def test_harmlos_nennen_hilft_claude_nicht(bau):
    """In einem Chat fragt ein Knopf ohne Namen weiter, auch wenn Claude sagt, er heisse "Emoji"."""
    w = bau(pr.discord())
    antwort(w, "elemente")
    nr = next(i for i, e in enumerate(w.elements) if e.rect == (1910, 1320, 1950, 1360))
    w.run_round([at.ruf("klick_element", nummer=nr, name="Emoji")])
    assert len(w.approval_card.fragen) + len(w.approval_card.countdowns) == 1 and w.hands.trifft == []


# -- die Liste für Claude ------------------------------------------------------------------------------------------------------------
def test_die_liste_nennt_zustand_und_kuerzt_lange_reihen(bau):
    w = bau(pr.discord())
    liste = antwort(w, "elemente")
    assert re.search(r"\d+: button 'Stummschalten' \(\d+, \d+\), stumm", liste) and "... weitere treeitem, zu finden mit suche" in liste and len(liste.splitlines()) < 60
    suche = antwort(w, "elemente", suche="Mikro")
    nr = int(suche.split(":")[0])
    assert w.elements[nr].name == "Stummschalten" and "derselbe Schalter" in suche
    kanal = antwort(w, "elemente", suche="kanal-117")
    assert "kanal-117" in kanal


def test_zwei_gleiche_knoepfe_unterscheidet_der_bereich(bau):
    p = pr.discord()
    ruf = pr.Ding("group", "Anruf mit Lea", (340, 0, 2000, 200), pr.Ding("button", "Stummschalten", (900, 100, 940, 140), schalter=False))
    p.ganz.kinder[0].kinder.append(ruf)
    ruf.eltern = p.ganz.kinder[0]
    for d in (ruf, *ruf.alle()):
        d.program = p
    w = bau(p, "Klick auf Stummschalten")
    text = antwort(w, "klick_element", name="Stummschalten")
    assert "gibt es hier 2 Mal" in text and "in «Anruf mit Lea»" in text and "in «Benutzerbereich»" in text and w.hands.trifft == []
    w._stuck = None
    w.said.append("Entmute mich")
    text = antwort(w, "klick_element", name="Stummschalten")
    assert w.hands.trifft[0].kasten == (210, 1330, 242, 1362) and "Benutzerbereich" in text


def test_nein_falsch_vergisst_den_gelernten_knopf(bau, tmp_path):
    uhr = [1000.0]
    g = buttons.ButtonMemory(tmp_path / "knoepfe.json", lambda: uhr[0])
    g.not_found("paint.exe", "Formen")
    g.chosen("paint.exe", {"typ": "button", "kennung": "Shapes"})
    assert buttons.ButtonMemory(tmp_path / "knoepfe.json", lambda: uhr[0]).way("paint.exe", "Formen") is None  # erst nach dem Auftrag
    g.finish()
    assert buttons.ButtonMemory(tmp_path / "knoepfe.json", lambda: uhr[0]).way("paint.exe", "Formen")["merkmal"]["kennung"] == "Shapes"
    uhr[0] += 60
    g.was_wrong()
    assert buttons.ButtonMemory(tmp_path / "knoepfe.json", lambda: uhr[0]).way("paint.exe", "Formen") is None
    (tmp_path / "knoepfe.json").write_text("kaputt")
    assert buttons.ButtonMemory(tmp_path / "knoepfe.json").entries == {}


# -- Was ist zu lesen, und mit wem ist der Chat offen? (sequence.py, recipient.py) ------------------------------------------------------------------
def test_alles_was_zu_lesen_ist_auch_im_fenster_daneben(bau):
    """Windows gibt es in einem Aufruf je Fenster; Weggerolltes und Namenloses fehlt."""
    p = pr.explorer()
    p.innen = pr.Programm(12, "brave.exe", "Meine Ablage - Google Drive - Brave", pr.Ding("text", "1 Upload  abgeschlossen", (1500, 1300, 1900, 1340)), pr.Ding("text", "Alt", (0, 0, 5, 5), sichtbar=False), framework="Chrome")
    w = bau(p)
    assert "Neu" in uia.texts() and "1 Upload abgeschlossen" not in uia.texts()
    assert {"Neu", "1 Upload abgeschlossen"} <= set(uia.texts([12])) and "Alt" not in uia.texts([12]) and "" not in uia.texts()
    assert w.hands.windows.gezaehlt["FindAllBuildCache"] == 7 and [e.name for e in uia.search("Upload", only_in=[12])] == ["1 Upload  abgeschlossen"] and uia.search("Upload") == []


@pytest.mark.parametrize("programm, liste, oben", [(pr.claude("Morph Bau"), "Morph Design", ["Morph Bau"]), (pr.claude("Morph Bau", kopf=False), "Morph Design", []), (pr.whatsapp("Lea Muster"), "Kontakt 3", ["Lea Muster"]),
                                                   (pr.discord(), "kanal-3 (Textkanal)", [])])
def test_mit_wem_der_chat_offen_ist(bau, programm, liste, oben):
    """Der Verlauf dazwischen zählt nicht, auch wenn dort Namen aus der Liste vorkommen."""
    bau(programm)
    da = uia.open_chat()
    assert liste in [n for n, _ in da["liste"]] and da["oben"] == oben and not any("Thema" in n or "Nachricht 1" in n for n, _ in da["liste"])


def test_haengt_das_programm_kostet_auch_das_nur_kurz(bau):
    p = pr.claude()
    bau(p)
    p.haengt = threading.Event()
    try:
        t = time.perf_counter()
        assert uia.open_chat(0.1) is None and uia.texts(deadline_s=0.1) is None and time.perf_counter() - t < 0.4
    finally:
        p.haengt.set()
