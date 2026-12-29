"""des Nutzers Nachmittag vom 24.12.2026: In einem Tab von Brave fügte Morph einen Bericht in einen Chat ein. Vier Minuten später spielte er in einem ganz anderen Tab ein Spiel (WebGrid, ein Raster aus Feldern ohne
Namen), und siebenmal kam eine Karte "könnte senden", mit dem Text aus dem Chat darauf. "Das darf nicht sein. Wirklich peinlich, immer noch."

Nachgestellt mit seiner Lage: sein Name statt der Taste, "Karten: Nur bei Wichtigem", Opus, und mit den wirklichen Fragen an Windows (uia.py) an nachgebauten Tabs. Der zweite Teil sind die Fälle, in denen die
Karte bleiben muss: Der Text steht auf dieser Seite, auch wenn ihr Titel inzwischen anders heisst."""
from types import SimpleNamespace as N

import pytest

import attrappen as at
from morph.desktop import uia
from morph.safety.gatekeeper import Target
from test_alltag import antwort, bau, fertig  # noqa: F401
from test_ja import El
from test_karten_wichtig import sprich, warte_auf_karte, wie_am_pc, zeilen

BERICHT = "11. «Prüf dich», hier ist der Bericht:"


class Tab:
    def __init__(self, titel, host, nummer):
        self.title, self.host = titel, host
        self.seite = El("Document", nummer, El("Pane", 1))
        self.field, self.flaeche = El("Edit", nummer + 1, self.seite, wert=""), El("Group", nummer + 2, self.seite)

    def neu_geladen(self, nummer):
        self.seite.Element = N(GetRuntimeId=lambda: (42, nummer), CurrentIsPassword=False)


class Browser(at.Haende):
    """Ein Fenster von Brave mit Tabs. Was er in ein Feld schreibt, steht danach im Feld dieses Tabs. Auf seinem PC lag ein Bild in der Zwischenablage."""
    process = "brave.exe"

    def __init__(self, **tabs):
        super().__init__()
        self.tabs, self.an, self.im_feld, self.nennt_adresse, self.nennt_seite, self.knopf = tabs, next(iter(tabs)), False, True, True, None
        self.ablage = ("anderes", None)

    @property
    def tab(self): return self.tabs[self.an]
    def title(self): return f"{self.tab.title} - Brave"
    def front_target(self): return Target(self.process, self.title())
    def target_in_focus(self): return Target(self.process, self.title(), "", "edit" if self.im_feld else "document")

    def target_at(self, x, y):
        if x < 400:  # links das Textfeld, rechts die Fläche; knopf: Was Windows dort nennt
            return Target(self.process, self.title(), "", "edit")
        return Target(self.process, self.title(), *(self.knopf or ("", "group")))

    def click(self, x, y, art, tasten):
        super().click(x, y, art, tasten)
        self.im_feld = x < 400

    def type_text(self, text, halt):
        super().type_text(text, halt)
        self.tab.field.value += text

    def key(self, kombi, mal):
        super().key(kombi, mal)
        if kombi == "ctrl+v" and self.im_feld:
            self.tab.field.value += "Prüfbericht von Morph"

    def read_clipboard(self): return self.ablage
    def front_address(self): return self.tab.host if self.nennt_adresse else ""

    # die wirklichen Funktionen; sie fragen das nachgebaute Windows unten
    field_trace, drafts, page_at, front_page = staticmethod(uia.field_trace), staticmethod(uia.drafts), staticmethod(uia.page_at), staticmethod(uia.front_page)


@pytest.fixture
def browser(monkeypatch):
    b = Browser(chat=Tab("Morph 9.2 testen - Claude", "claude.ai", 100), spiel=Tab("Play Webgrid | Neuralink", "neuralink.com", 200))
    monkeypatch.setattr(uia, "_auto", lambda: N(GetFocusedControl=lambda: b.tab.field if b.im_feld else b.tab.seite, ControlFromPoint=lambda x, y: b.tab.field if x < 400 else b.tab.flaeche))
    monkeypatch.setattr(uia, "w", N(user32=N(GetForegroundWindow=lambda: 1, WindowFromPoint=lambda p: 1), POINT=lambda x, y: (x, y), root=lambda h: h, title_of=lambda h: b.title(), process_of=lambda h: b.process))
    monkeypatch.setattr(uia, "pid_of", lambda h: 99)
    seite = uia._page
    monkeypatch.setattr(uia, "_page", lambda c, s=0.0: seite(c, 9.0) if b.nennt_seite else ())  # ein voller Rechner beim Testen ist kein langsames Windows
    return b


def an_seinem_pc(d, b, karten="wichtig"):
    d = wie_am_pc(d, karten)
    d.config["freigabe"]["countdown_nur_mit_taste"] = False
    d.approval_card.countdown_s = 0.05
    d.tools.hands = d.hands = d.hand = b
    d.tools.options.paste_from, d.tools.paste_pause_s = 40, 0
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
    assert zeilen(d, "karte") == [] and d.hands.tabs["chat"].field.value.endswith("Prüfbericht von Morph")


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
    assert [x.text.strip() for x in d.tools._written if x.arrived] == [BERICHT, "(aus der Zwischenablage eingefügt)"]
    auftrag(d, "Morph, klick da", flaeche())
    assert str([p for p in d.stage.post if p["art"] == "karte"][-1]).count(BERICHT) == 1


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
        d.tools.run_round([tippen("Hallo")])
    browser.an = "spiel"
    assert auftrag(d, "Morph, spiel mal das Spiel da", flaeche()) == []
    browser.an = "t3"
    assert len(auftrag(d, "Morph, klick da", flaeche())) == 1  # dort steht noch etwas


# -- Und hier muss sie bleiben ------------------------------------------------------------------------------------------------------------------------
def nachgelesen(d):
    d.tools.pages.thread.join(5)


@pytest.mark.parametrize("wie", ["gleich", "zaehler", "anderer titel", "neu geladen", "windows sagt nichts", "gleicher rechner", "zurueck vom spiel"])
def test_auf_der_seite_mit_dem_text_kommt_sie_weiter(bau, browser, wie):  # noqa: F811
    d, chat = an_seinem_pc(bau(opus=True), browser), browser.tabs["chat"]
    if wie in ("windows sagt nichts", "gleicher rechner"):
        browser.nennt_seite, browser.nennt_adresse = False, wie == "gleicher rechner"
    fuegt_den_bericht_ein(d)
    nachgelesen(d)
    if wie == "zaehler":
        chat.title = "(1) " + chat.title
        chat.neu_geladen(900)
    elif wie == "neu geladen":
        chat.neu_geladen(900)
    elif wie != "gleich" and wie != "zurueck vom spiel":
        chat.title = "Lea hat dir geschrieben"  # den Titel ändert eine Seite selbst, er allein beweist nichts
    if wie == "zurueck vom spiel":
        browser.an = "spiel"
        assert auftrag(d, "Morph, spiel mal das Spiel da", flaeche()) == []
        browser.an = "chat"
    assert len(auftrag(d, "Morph, klick da", flaeche())) == 1
    karte = [p for p in d.stage.post if p["art"] == "karte"][-1]
    assert BERICHT in str(karte)


def test_ein_senden_knopf_fragt_ueberall_und_zeigt_keinen_text_von_anderswo(bau, browser):  # noqa: F811
    d = an_seinem_pc(bau(opus=True), browser)
    fuegt_den_bericht_ein(d)
    browser.an, browser.knopf = "spiel", ("Senden", "button")
    d.claude.antworten = [at.antwort(flaeche()), antwort("Fertig.")]
    sprich(d, "Morph, spiel mal das Spiel da")
    warte_auf_karte(d)
    karte = [p for p in d.stage.post if p["art"] == "karte"][-1]
    d.emergency_stop()
    fertig(d)
    assert zeilen(d, "karte")[0]["wie"] == "frage" and BERICHT not in str(karte) and browser.taten()[-1][0] != "left_click"


def test_schick_es_ab_meint_nicht_den_knopf_in_einem_anderen_tab(bau, browser):  # noqa: F811
    w = an_seinem_pc(bau(opus=True), browser).tools
    browser.knopf = "Senden", "button"
    w.said.append("Schreib Hallo Lea und schick es ab")
    w.run_round([im_feld(), tippen("Hallo Lea")])
    browser.an = "spiel"
    lage = browser.target_at(900, 300)
    from morph.safety.gatekeeper import check
    w.pages.new_action((900, 300))
    assert w._how_to_ask("left_click", {}, lage, check("left_click", {}, lage, w.rules))[0] == "frage"
    browser.an = "chat"
    w.pages.new_action((900, 300))
    assert [x.text for x in w._written_here(browser.target_at(900, 300))] == ["Hallo Lea"]


def test_senden_auf_einer_seite_vergisst_den_text_auf_der_anderen_nicht(bau, browser):  # noqa: F811
    d = an_seinem_pc(bau(opus=True), browser)
    fuegt_den_bericht_ein(d)
    w = d.tools
    browser.an, browser.im_feld = "spiel", True
    w.run_round([tippen("Hallo")])
    w.approval_card = at.Freigabe(True)
    browser.knopf = ("Senden", "button")
    w.run_round([flaeche()])
    browser.knopf = None
    assert [x.text.strip() for x in w._written] == [BERICHT, "(aus der Zwischenablage eingefügt)"] and "brave.exe" in w.typed_into
    vorher = len(w.approval_card.fragen + w.approval_card.countdowns)
    w.run_round([flaeche()])
    assert len(w.approval_card.fragen + w.approval_card.countdowns) == vorher  # hier ist nichts mehr zu senden
    browser.an = "chat"
    w.run_round([flaeche()])
    assert len(w.approval_card.fragen + w.approval_card.countdowns) == vorher + 1


def test_pruef_dich_sagt_ob_windows_die_seite_nennt_aber_nie_welche(browser, monkeypatch):
    from morph.common import configuration
    from morph.self_checks import self_test as st
    from morph.audio import other_sounds
    fenster = N(hwnd=1, title=browser.title(), process="brave.exe", left=400, top=0, right=2000, bottom=900, minimized=False)
    w = N(all_windows=lambda: [fenster], root=lambda h: h, user32=N(WindowFromPoint=lambda p: 1), POINT=lambda x, y: (x, y))
    monkeypatch.setattr(other_sounds, "windows_page", lambda f: N(address=browser.front_address()))
    u = N(windows=w, uia=uia, config=configuration.read())
    u.expect = lambda ja, grund: None if ja else (_ for _ in ()).throw(st.Fails(grund))
    text = st._tabs(u)
    assert "Dokument erkannt: ja" in text and "claude.ai" not in text and "Morph" not in text
    browser.nennt_seite = browser.nennt_adresse = False
    with pytest.raises(st.Fails):
        st._tabs(u)
    fenster.minimized = True
    with pytest.raises(st.Skipped):
        st._tabs(u)


def test_die_adresse_des_fensters_vorn_gilt_nicht_fuer_eines_daneben(bau, browser):  # noqa: F811
    """Zwei Fenster nebeneinander: Vorn ist das Spiel, geklickt wird im Chat dahinter, dessen Titel inzwischen anders heisst und dessen Dokument Windows nicht nennt."""
    d = an_seinem_pc(bau(opus=True), browser)
    browser.nennt_seite = False
    fuegt_den_bericht_ein(d)
    nachgelesen(d)
    browser.tabs["chat"].title = "Lea hat dir geschrieben"
    browser.front_target, browser.front_address = lambda: Target("brave.exe", "Play Webgrid | Neuralink - Brave"), lambda: "neuralink.com"
    assert len(auftrag(d, "Morph, klick da", flaeche())) == 1
