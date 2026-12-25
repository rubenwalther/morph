"""des Nutzers Nachmittag vom 24.12.2026: In einem Tab von Brave fügte Morph einen Bericht in einen Chat ein. Vier Minuten später spielte er in einem ganz anderen Tab ein Spiel (WebGrid, ein Raster aus Feldern ohne
Namen), und siebenmal kam eine Karte "könnte senden", mit dem Text aus dem Chat darauf. "Das darf nicht sein. Wirklich peinlich, immer noch."

Nachgestellt mit seiner Lage: sein Name statt der Taste, "Karten: Nur bei Wichtigem", Opus, und mit den wirklichen Fragen an Windows (uia.py) an nachgebauten Tabs. Der zweite Teil sind die Fälle, in denen die
Karte bleiben muss: Der Text steht auf dieser Seite, auch wenn ihr Titel inzwischen anders heisst."""
from types import SimpleNamespace as N

import pytest

import attrappen as at
from dirigent import uia
from dirigent.pfoertner import Lage
from test_alltag import antwort, bau, fertig  # noqa: F401
from test_ja import El
from test_karten_wichtig import sprich, warte_auf_karte, wie_am_pc, zeilen

BERICHT = "11. «Prüf dich», hier ist der Bericht:"


class Tab:
    def __init__(self, titel, host, nummer):
        self.titel, self.host = titel, host
        self.seite = El("Document", nummer, El("Pane", 1))
        self.feld, self.flaeche = El("Edit", nummer + 1, self.seite, wert=""), El("Group", nummer + 2, self.seite)

    def neu_geladen(self, nummer):
        self.seite.Element = N(GetRuntimeId=lambda: (42, nummer), CurrentIsPassword=False)


class Browser(at.Haende):
    """Ein Fenster von Brave mit Tabs. Was er in ein Feld schreibt, steht danach im Feld dieses Tabs. Auf seinem PC lag ein Bild in der Zwischenablage."""
    prozess = "brave.exe"

    def __init__(self, **tabs):
        super().__init__()
        self.tabs, self.an, self.im_feld, self.nennt_adresse, self.nennt_seite, self.knopf = tabs, next(iter(tabs)), False, True, True, None
        self.ablage = ("anderes", None)

    @property
    def tab(self): return self.tabs[self.an]
    def titel(self): return f"{self.tab.titel} - Brave"
    def lage_vorn(self): return Lage(self.prozess, self.titel())
    def lage_fokus(self): return Lage(self.prozess, self.titel(), "", "edit" if self.im_feld else "document")

    def lage_bei(self, x, y):
        if x < 400:  # links das Textfeld, rechts die Fläche; knopf: Was Windows dort nennt
            return Lage(self.prozess, self.titel(), "", "edit")
        return Lage(self.prozess, self.titel(), *(self.knopf or ("", "group")))

    def klick(self, x, y, art, tasten):
        super().klick(x, y, art, tasten)
        self.im_feld = x < 400

    def tippe(self, text, halt):
        super().tippe(text, halt)
        self.tab.feld.wert += text

    def taste(self, kombi, mal):
        super().taste(kombi, mal)
        if kombi == "ctrl+v" and self.im_feld:
            self.tab.feld.wert += "Prüfbericht von Morph"

    def ablage_lesen(self): return self.ablage
    def adresse_vorn(self): return self.tab.host if self.nennt_adresse else ""

    # die wirklichen Funktionen; sie fragen das nachgebaute Windows unten
    feld_spur, entwuerfe, seite_bei, seite_vorn = staticmethod(uia.feld_spur), staticmethod(uia.entwuerfe), staticmethod(uia.seite_bei), staticmethod(uia.seite_vorn)


@pytest.fixture
def browser(monkeypatch):
    b = Browser(chat=Tab("Morph 9.2 testen - Claude", "claude.ai", 100), spiel=Tab("Play Webgrid | Neuralink", "neuralink.com", 200))
    monkeypatch.setattr(uia, "_auto", lambda: N(GetFocusedControl=lambda: b.tab.feld if b.im_feld else b.tab.seite, ControlFromPoint=lambda x, y: b.tab.feld if x < 400 else b.tab.flaeche))
    monkeypatch.setattr(uia, "w", N(user32=N(GetForegroundWindow=lambda: 1, WindowFromPoint=lambda p: 1), POINT=lambda x, y: (x, y), wurzel=lambda h: h, titel_von=lambda h: b.titel(), prozess_von=lambda h: b.prozess))
    monkeypatch.setattr(uia, "_pid", lambda h: 99)
    seite = uia._seite
    monkeypatch.setattr(uia, "_seite", lambda c, s=0.0: seite(c, 9.0) if b.nennt_seite else ())  # ein voller Rechner beim Testen ist kein langsames Windows
    return b


def an_seinem_pc(d, b, karten="wichtig"):
    d = wie_am_pc(d, karten)
    d.k["freigabe"]["countdown_nur_mit_taste"] = False
    d.freigabe.countdown_s = 0.05
    d.werkzeuge.haende = d.haende = d.hand = b
    d.werkzeuge.einfuegen_ab, d.werkzeuge.einfuegen_pause_s = 40, 0
    return d


def im_feld(): return at.ruf("left_click", True, coordinate=[100, 400])
def flaeche(x=900): return at.ruf("left_click", True, coordinate=[x, 300])
def taste(t, **kw): return at.ruf("key", True, text=t, **kw)
def tippen(t): return at.ruf("type", True, text=t)


def auftrag(d, satz, *rufe):
    d.claude.antworten = [*(at.antwort(r) for r in rufe), antwort("Fertig.")]
    sprich(d, satz)
    fertig(d)
    return zeilen(d, "karte")


def fuegt_den_bericht_ein(d):
    """16:17:39 bis 16:17:43, Handgriff für Handgriff aus dem Protokoll: Der erste Text mit Umbrüchen ging nicht (in der Zwischenablage lag ein Bild), dann zeilenweise, dann Strg+V. Abgeschickt hat er nichts."""
    auftrag(d, "Morph, füg den Bericht bei Claude ein", im_feld(), taste("ctrl+End"), tippen(BERICHT + "\n\n" + BERICHT), taste("shift+Return", repeat=2), tippen(BERICHT), taste("shift+Return"), taste("ctrl+v"))
    assert zeilen(d, "karte") == [] and d.haende.tabs["chat"].feld.wert.endswith("Prüfbericht von Morph")


# -- Sieben Karten ------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("karten", ["wichtig", "immer"])
def test_ein_spiel_in_einem_anderen_tab_bekommt_keine_karte(bau, browser, karten):  # noqa: F811
    d = an_seinem_pc(bau(opus=True), browser, karten)
    fuegt_den_bericht_ein(d)
    browser.an = "spiel"
    auftrag(d, "Morph, spiel mal das Spiel da", flaeche(), flaeche(860), flaeche(994), flaeche(994))
    auftrag(d, "Morph, mach weiter", flaeche(994))
    auftrag(d, "Morph, nochmal, so schnell du kannst", flaeche(1092), flaeche(633))
    assert [z["grund"] for z in zeilen(d, "karte")] == []
    assert sum(t[0] == "left_click" and t[1] > 400 for t in browser.taten()) == 7


def test_auch_das_erste_mal_steht_nur_da_was_wirklich_ankam(bau, browser):  # noqa: F811
    """Auf seiner Karte stand der Satz zweimal: Der erste Versuch war abgelehnt, bevor ein Zeichen dastand."""
    d = an_seinem_pc(bau(opus=True), browser)
    fuegt_den_bericht_ein(d)
    assert [x.text.strip() for x in d.werkzeuge._geschrieben if x.da] == [BERICHT, "(aus der Zwischenablage eingefügt)"]
    auftrag(d, "Morph, klick da", flaeche())
    assert str([p for p in d.buehne.post if p["art"] == "karte"][-1]).count(BERICHT) == 1


@pytest.mark.parametrize("nennt", ["seite", "adresse"])
def test_eines_von_beiden_genuegt_das_dokument_oder_der_rechner_in_der_adresszeile(bau, browser, nennt):  # noqa: F811
    d = an_seinem_pc(bau(opus=True), browser)
    browser.nennt_seite, browser.nennt_adresse = nennt == "seite", nennt == "adresse"
    fuegt_den_bericht_ein(d)
    nachgelesen(d)
    browser.an = "spiel"
    assert auftrag(d, "Morph, spiel mal das Spiel da", flaeche(), flaeche(860)) == []


def test_viele_felder_auf_vielen_seiten_machen_nicht_jede_seite_ungewiss(bau, browser):  # noqa: F811
    """Nach dreissig Feldern hiess es bis zum Neustart bei jedem Klick "könnte senden"."""
    d = an_seinem_pc(bau(opus=True), browser)
    for i in range(40):
        browser.tabs[f"t{i}"] = Tab(f"Formular {i}", f"seite{i}.example", 1000 + 10 * i)
        browser.an, browser.im_feld = f"t{i}", True
        d.werkzeuge.runde([tippen("Hallo")])
    browser.an = "spiel"
    assert auftrag(d, "Morph, spiel mal das Spiel da", flaeche()) == []
    browser.an = "t3"
    assert len(auftrag(d, "Morph, klick da", flaeche())) == 1  # dort steht noch etwas


# -- Und hier muss sie bleiben ------------------------------------------------------------------------------------------------------------------------
def nachgelesen(d):
    d.werkzeuge.seiten.faden.join(5)


@pytest.mark.parametrize("wie", ["gleich", "zaehler", "anderer titel", "neu geladen", "windows sagt nichts", "gleicher rechner", "zurueck vom spiel"])
def test_auf_der_seite_mit_dem_text_kommt_sie_weiter(bau, browser, wie):  # noqa: F811
    d, chat = an_seinem_pc(bau(opus=True), browser), browser.tabs["chat"]
    if wie in ("windows sagt nichts", "gleicher rechner"):
        browser.nennt_seite, browser.nennt_adresse = False, wie == "gleicher rechner"
    fuegt_den_bericht_ein(d)
    nachgelesen(d)
    if wie == "zaehler":
        chat.titel = "(1) " + chat.titel
        chat.neu_geladen(900)
    elif wie == "neu geladen":
        chat.neu_geladen(900)
    elif wie != "gleich" and wie != "zurueck vom spiel":
        chat.titel = "Lea hat dir geschrieben"  # den Titel ändert eine Seite selbst, er allein beweist nichts
    if wie == "zurueck vom spiel":
        browser.an = "spiel"
        assert auftrag(d, "Morph, spiel mal das Spiel da", flaeche()) == []
        browser.an = "chat"
    assert len(auftrag(d, "Morph, klick da", flaeche())) == 1
    karte = [p for p in d.buehne.post if p["art"] == "karte"][-1]
    assert BERICHT in str(karte)


def test_ein_senden_knopf_fragt_ueberall_und_zeigt_keinen_text_von_anderswo(bau, browser):  # noqa: F811
    d = an_seinem_pc(bau(opus=True), browser)
    fuegt_den_bericht_ein(d)
    browser.an, browser.knopf = "spiel", ("Senden", "button")
    d.claude.antworten = [at.antwort(flaeche()), antwort("Fertig.")]
    sprich(d, "Morph, spiel mal das Spiel da")
    warte_auf_karte(d)
    karte = [p for p in d.buehne.post if p["art"] == "karte"][-1]
    d.notstopp()
    fertig(d)
    assert zeilen(d, "karte")[0]["wie"] == "frage" and BERICHT not in str(karte) and browser.taten()[-1][0] != "left_click"


def test_schick_es_ab_meint_nicht_den_knopf_in_einem_anderen_tab(bau, browser):  # noqa: F811
    w = an_seinem_pc(bau(opus=True), browser).werkzeuge
    browser.knopf = "Senden", "button"
    w.gesagt.append("Schreib Hallo Lea und schick es ab")
    w.runde([im_feld(), tippen("Hallo Lea")])
    browser.an = "spiel"
    lage = browser.lage_bei(900, 300)
    from dirigent.pfoertner import pruefe
    w.seiten.neu((900, 300))
    assert w._wie_fragen("left_click", {}, lage, pruefe("left_click", {}, lage, w.regeln))[0] == "frage"
    browser.an = "chat"
    w.seiten.neu((900, 300))
    assert [x.text for x in w._steht_hier(browser.lage_bei(900, 300))] == ["Hallo Lea"]


def test_senden_auf_einer_seite_vergisst_den_text_auf_der_anderen_nicht(bau, browser):  # noqa: F811
    d = an_seinem_pc(bau(opus=True), browser)
    fuegt_den_bericht_ein(d)
    w = d.werkzeuge
    browser.an, browser.im_feld = "spiel", True
    w.runde([tippen("Hallo")])
    w.freigabe = at.Freigabe(True)
    browser.knopf = ("Senden", "button")
    w.runde([flaeche()])
    browser.knopf = None
    assert [x.text.strip() for x in w._geschrieben] == [BERICHT, "(aus der Zwischenablage eingefügt)"] and "brave.exe" in w.getippt
    vorher = len(w.freigabe.fragen + w.freigabe.countdowns)
    w.runde([flaeche()])
    assert len(w.freigabe.fragen + w.freigabe.countdowns) == vorher  # hier ist nichts mehr zu senden
    browser.an = "chat"
    w.runde([flaeche()])
    assert len(w.freigabe.fragen + w.freigabe.countdowns) == vorher + 1


def test_pruef_dich_sagt_ob_windows_die_seite_nennt_aber_nie_welche(browser, monkeypatch):
    from dirigent import konfig, selbsttest as st, ton
    fenster = N(hwnd=1, titel=browser.titel(), prozess="brave.exe", links=400, oben=0, rechts=2000, unten=900, klein=False)
    w = N(alle_fenster=lambda: [fenster], wurzel=lambda h: h, user32=N(WindowFromPoint=lambda p: 1), POINT=lambda x, y: (x, y))
    monkeypatch.setattr(ton, "windows_seite", lambda f: N(adresse=browser.adresse_vorn()))
    u = N(w=w, uia=uia, k=konfig.lies())
    u.soll = lambda ja, grund: None if ja else (_ for _ in ()).throw(st.GehtNicht(grund))
    text = st._tabs(u)
    assert "Dokument erkannt: ja" in text and "claude.ai" not in text and "Morph" not in text
    browser.nennt_seite = browser.nennt_adresse = False
    with pytest.raises(st.GehtNicht):
        st._tabs(u)
    fenster.klein = True
    with pytest.raises(st.Ausgelassen):
        st._tabs(u)


def test_die_adresse_des_fensters_vorn_gilt_nicht_fuer_eines_daneben(bau, browser):  # noqa: F811
    """Zwei Fenster nebeneinander: Vorn ist das Spiel, geklickt wird im Chat dahinter, dessen Titel inzwischen anders heisst und dessen Dokument Windows nicht nennt."""
    d = an_seinem_pc(bau(opus=True), browser)
    browser.nennt_seite = False
    fuegt_den_bericht_ein(d)
    nachgelesen(d)
    browser.tabs["chat"].titel = "Lea hat dir geschrieben"
    browser.lage_vorn, browser.adresse_vorn = lambda: Lage("brave.exe", "Play Webgrid | Neuralink - Brave"), lambda: "neuralink.com"
    assert len(auftrag(d, "Morph, klick da", flaeche())) == 1
