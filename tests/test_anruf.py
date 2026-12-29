"""Anrufen und Klicken in Discord, gegen ein Discord, das so träge ist wie das echte (discord_lebt.py)."""
import re
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
import discord_lebt as dc  # noqa: E402
import programme as pr  # noqa: E402
from discord_lebt import R, bau, karte_an, klick, tu  # noqa: E402
from morph.desktop import phone_calls, buttons  # noqa: E402
from morph.desktop.phone_calls import Person, command, fit, person_from, asked_for, choose  # noqa: E402
from morph.safety.gatekeeper import ALLOWED, ASK, Target, check, is_chat_search  # noqa: E402
from morph.language.understanding import norm, understand  # noqa: E402

from test_alltag import bau as dirigent, blasen, fertig, sagen  # noqa: E402,F401
from program_parts import main_source  # noqa: E402

VOR_DEM_KLICK = 0.4  # so lange lag im Protokoll zwischen Taste und Klick derselben Antwort


# -- so lief es am 23.12.2026 um 22:57 ---------------------------------------------------------------------------------------------------
def wie_im_protokoll(w, letzte="BackSpace"):
    """Dieselben Aufrufe in derselben Reihenfolge wie im Protokoll, 22:57:16 bis 22:57:43. Welche Taste vor dem ersten Klick kam, steht nicht darin."""
    d = w.hands.win.vorn
    tu(w, "fenster", titel="Discord", platz="vorn")
    tu(w, "elemente", suche="Alex")
    tu(w, "key", True, text="ctrl+k")
    tu(w, "type", True, text="alex")
    tu(w, "warte_bis", bedingung="ruhig", max_s=1)
    tu(w, "key", True, text="ctrl+a")
    tu(w, "type", True, text="Alex")
    tu(w, "warte_bis", bedingung="ruhig", max_s=1)
    tu(w, "key", True, text=letzte)
    w.clock.__self__.t -= dc.RUNDE_S - min(VOR_DEM_KLICK, dc.RUNDE_S)
    erster = klick(w, dc.NEBEN_DEM_FENSTER)  # 22:57:28: Karte, 3 s, dann "ein anderes Ziel an dieser Stelle"
    if not d.offen_switcher():
        tu(w, "key", True, text="ctrl+k")
    zweiter = klick(w, (758, 325 + 44 * d.treffer().index("Drachenmir")))
    tu(w, "warte_bis", bedingung="fenster", titel="Discord")
    dritter = klick(w, dc.OHNE_NAMEN)  # 22:57:35: Karte mit der falschen Person
    vierter = klick(w, dc.ANRUF)
    return erster, zweiter, dritter, vierter


@pytest.mark.parametrize("letzte", ["BackSpace", "Escape"])
def test_der_anruf_vom_23_12_geht_ohne_karte(monkeypatch, letzte):
    """Vorher: zwei Karten, auf einer stand die falsche Person, und nach einer war "ein anderes Ziel an dieser Stelle"."""
    w, d = bau(monkeypatch, "Ruf Alex auf Discord an")
    antworten = wie_im_protokoll(w, letzte)
    assert karte_an(w) == [] and all(gut for _, gut in antworten) and [x[:2] for x in d.angerufen] == [("Drachenmir", "sprache")] and d.gesendet == []


# -- Suchen ist nicht Schreiben -----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("prozess, titel, typ, name, sucht", [
    ("Discord.exe", "@Nora - Discord", "combobox", "Quick Switcher", True), ("slack.exe", "Lea (DM) - Arbeit - Slack", "combobox", "Abfrage", True), ("slack.exe", "x - Slack", "combobox", "An:", True),
    ("WhatsApp.Root.exe", "WhatsApp", "edit", "Sucheingabefeld", True), ("ms-teams.exe", "Chat | Microsoft Teams", "edit", "Suchen", True), ("Discord.exe", "x - Discord", "edit", "Lerngruppe durchsuchen", True),
    ("claude.exe", "Claude", "combobox", "Einstellungen durchsuchen", True), ("brave.exe", "Discord | @Lea - Brave", "combobox", "Quick Switcher", True),
    ("Discord.exe", "@Nora - Discord", "edit", "Nachricht an @Nora", False), ("Discord.exe", "#suche | Lerngruppe - Discord", "edit", "Nachricht an #suche", False), ("Discord.exe", "x", "edit", "Message #search", False),
    ("Discord.exe", "x", "combobox", "Nachricht an @Nora", False), ("ms-teams.exe", "x", "combobox", "Type a message", False), ("WhatsApp.Root.exe", "WhatsApp", "edit", "Nachricht eingeben", False),
    ("Discord.exe", "x", "edit", "", False), ("Discord.exe", "x", "combobox", "", False), ("claude.exe", "Claude", "edit", "Prompt an Claude schreiben", False), ("chatgpt.exe", "ChatGPT", "combobox", "Chat with ChatGPT", False),
    ("notepad.exe", "Editor", "edit", "Suchen", False), ("Discord.exe", "x", "listitem", "Quick Switcher", False)])
def test_was_ein_suchfeld_ist(prozess, titel, typ, name, sucht):
    assert is_chat_search(Target(prozess, titel, name, typ)) is sucht


def test_enter_in_der_suche_fragt_nicht_in_der_nachricht_schon():
    enter = lambda name, typ="combobox", **d: check("key", {"text": "Return", **d}, Target("Discord.exe", "@Nora - Discord", name, typ), R).kind  # noqa: E731
    assert enter("Quick Switcher") == ALLOWED and enter("Nachricht an @Nora", "edit") == ASK and enter("Nachricht an #suche", "edit") == ASK


def test_ein_begonnener_entwurf_bleibt_geschuetzt(monkeypatch):
    """Morph schreibt eine Nachricht, sucht danach jemanden und klickt auf etwas ohne Namen: Das könnte den Text abschicken."""
    w, d = bau(monkeypatch, "Schreib Nora, dass ich später komme", ja=False)
    d.since = w.clock() - 60  # der Cursor steht in der Nachricht
    tu(w, "type", True, text="Ich komme später")
    klick(w, dc.OHNE_NAMEN)
    assert len(karte_an(w)) == 1 and "Ich komme später" in karte_an(w)[0] and ("group", "") not in d.gedrueckt and w._written


def test_auch_ein_entwurf_den_er_selbst_begonnen_hat(monkeypatch):
    w, d = bau(monkeypatch, "Klick oben rechts auf das Symbol", ja=False, entwurf="Hey Nora, ich wollte noch")
    klick(w, dc.OHNE_NAMEN)
    assert len(karte_an(w)) == 1 and ("group", "") not in d.gedrueckt


def test_sagt_windows_nicht_was_im_feld_steht_zaehlt_wie_nah_er_klickt(monkeypatch):
    """Bis zum 24.12. kam auch oben rechts eine Karte. Dort sitzt in keinem Chat der Knopf zum Senden, neben dem Textfeld schon."""
    w, d = bau(monkeypatch, "Klick oben rechts auf das Symbol", werte=False)
    assert klick(w, dc.OHNE_NAMEN)[1] and karte_an(w) == [] and w.log.gibt("weit_vom_textfeld")
    baue = dc.Discord._baue

    def mit_knopf(self):
        baum = baue(self)
        baum.kinder[0].kinder.append(pr.Ding("button", "", (1620, 920, 1680, 970)))
        baum.kinder[0].kinder[-1].eltern = baum.kinder[0]
        return baum
    monkeypatch.setattr(dc.Discord, "_baue", mit_knopf)
    w, d = bau(monkeypatch, "Klick auf das Symbol", ja=False, werte=False)
    klick(w, (1650, 945))
    assert len(karte_an(w)) == 1 and d.gedrueckt == [] and "Klick unten rechts in Discord" in karte_an(w)[0] and "bschicken an" not in karte_an(w)[0]


def test_war_der_text_schon_beim_tippen_nicht_zu_lesen_heisst_leer_nichts(monkeypatch):
    """Nennt ein Programm sein Feld immer leer, darf Morph daraus nicht schliessen, dass nichts dasteht."""
    w, d = bau(monkeypatch, "Schreib Nora, dass ich später komme", ja=False, luegt=True)
    d.since = w.clock() - 60
    tu(w, "type", True, text="Ich komme später")
    klick(w, dc.OHNE_NAMEN)
    assert len(karte_an(w)) == 1 and ("group", "") not in d.gedrueckt


def test_angehaengtes_kann_auch_ohne_text_hinausgehen(monkeypatch):
    baue = dc.Discord._baue

    def mit_anhang(self):
        baum = baue(self)
        baum.kinder[0].kinder.append(pr.Ding("button", "Anhang entfernen", (400, 860, 430, 890)))
        return baum
    monkeypatch.setattr(dc.Discord, "_baue", mit_anhang)
    w, d = bau(monkeypatch, "Klick auf das Symbol", ja=False)
    klick(w, dc.OHNE_NAMEN)
    assert len(karte_an(w)) == 1


def test_das_hauptprogramm_fragt_windows_wirklich():
    quelle = main_source()
    assert "self.has_draft = uia.has_draft" in quelle


def test_ein_eingefuegtes_bild_steht_in_keinem_feld(monkeypatch):
    w, d = bau(monkeypatch, "Füg das Bild ein und klick auf das Symbol")
    d.since = w.clock() - 60
    tu(w, "key", True, text="ctrl+v")
    klick(w, dc.OHNE_NAMEN)
    assert len(karte_an(w)) == 1


def test_leeres_feld_keine_karte(monkeypatch):
    """23.12., 11:51: zwei Karten auf einen Knopf ohne Namen, geschrieben hatte er nichts."""
    w, d = bau(monkeypatch, "Klick oben rechts auf das Symbol")
    assert klick(w, dc.OHNE_NAMEN)[1] and karte_an(w) == [] and d.gedrueckt == [("group", "")]


def test_nach_der_suche_gilt_der_naechste_text_wieder_als_nachricht(monkeypatch):
    w, d = bau(monkeypatch, "Schreib Tom hallo", ja=False)
    tu(w, "key", True, text="ctrl+k")
    tu(w, "type", True, text="Tom")
    w.clock.__self__.sleep(1)
    tu(w, "type", True, text="ate")  # Windows nennt jetzt den obersten Treffer statt des Felds: immer noch die Suche
    assert w._written == [] and w.typed_into == set()
    w.clock.__self__.sleep(1)
    tu(w, "key", True, text="Return")
    w.clock.__self__.sleep(1)
    tu(w, "type", True, text="Hallo Tom")
    assert [s.text for s in w._written] == ["Hallo Tom"] and "discord.exe" in w.typed_into and karte_an(w) == [] and d.open == "Tom"
    tu(w, "key", True, text="Return")
    assert len(karte_an(w)) == 1 and d.gesendet == []


# -- an wen es geht ------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("womit", ["klick", "enter"])
def test_solange_der_titel_nachhinkt_nennt_die_karte_nie_die_person_davor(monkeypatch, womit):
    """Die alte Karte sagte "an «Nora»", als schon Tom offen war."""
    w, d = bau(monkeypatch, "Klick auf das Symbol", werte=False)
    tu(w, "key", True, text="ctrl+k")
    tu(w, "type", True, text="Tom")
    w._written.append(dc.toolbox.Piece("discord.exe", ("discord.exe", "edit", "x"), "", "Hallo", old=True))
    w.clock.__self__.sleep(1)
    klick(w, dc.ERSTER_TREFFER) if womit == "klick" else tu(w, "key", True, text="Return")
    assert d.open == "Tom" and "Nora" in d.title
    klick(w, dc.OHNE_NAMEN)
    assert len(karte_an(w)) == 1 and "«Nora»" not in karte_an(w)[0] and w.log.gibt("an_wen")[0]["woher"] != "titel"
    w.clock.__self__.sleep(4)
    klick(w, dc.OHNE_NAMEN)
    assert "offen ist «Tom»" in karte_an(w)[1]  # ob der Klick etwas abschickt, weiss er nicht


def test_zieht_nur_der_titel_nach_klickt_er_nach_der_karte_trotzdem(monkeypatch):
    """Während die Karte stand, wurde aus "@Nora - Discord" "@Tom - Discord": früher "ein anderes Ziel an dieser Stelle"."""
    w, d = bau(monkeypatch, "Klick auf das Symbol", entwurf="Hallo")
    klick(w, (180, 224))  # Tom in der Liste links
    assert klick(w, dc.OHNE_NAMEN)[1] and len(karte_an(w)) == 1 and d.gedrueckt[-1] == ("group", "") and w.log.gibt("titel_nachgezogen")


def test_nennt_der_titel_lange_danach_noch_dieselbe_hat_der_klick_kein_gespraech_geoeffnet(monkeypatch):
    """Ein Klick auf eine Nachricht im Verlauf: Der Titel stimmt weiterhin."""
    w, d = bau(monkeypatch, "Klick auf das Symbol", werte=False)
    klick(w, (800, 160))
    w.clock.__self__.sleep(12)
    w._written.append(dc.toolbox.Piece("discord.exe", ("discord.exe", "edit", "x"), "", "Hallo", old=True))
    klick(w, dc.OHNE_NAMEN)
    assert "offen ist «Nora»" in karte_an(w)[0]


def test_oeffnet_inzwischen_jemand_anderes_klickt_er_nicht(monkeypatch):
    """Morph öffnete Tom, aber während der Karte öffnet der Nutzer Drachenmir."""
    w, d = bau(monkeypatch, "Klick auf das Symbol", entwurf="Hallo")
    klick(w, (180, 224))
    w.approval_card.beim_countdown = lambda: (d._oeffne("Drachenmir"), w.clock.__self__.sleep(4))
    text, gut = klick(w, dc.OHNE_NAMEN)
    assert not gut and "anderes Ziel" in text and d.gedrueckt[-1] != ("group", "")


# -- nach der Karte ------------------------------------------------------------------------------------------------------------------------
class Sieht(at.Augen):
    def spot(self, x, y): return "gleich"
    def same_spot(self, a, b): return False


def mit_karte(vorher, spaeter, woanders=None, satz="Klick da drauf", auch=None):
    """Ein Klick bei (300, 200) mit Karte; danach liegt dort etwas anderes. woanders: (Ort, Lage) des Gesuchten, auch: was `suche` sonst noch findet."""
    from test_ja import OPUS, karten, werk
    w = werk(satz, OPUS)
    w.eyes, orte = Sieht(), {}
    ort = lambda x, y, l: orte.setdefault((x, y), l) and N(role=l.role, name=l.element, x=x, y=y, rect=(x - 9, y - 9, x + 9, y + 9), enabled=True, visible=True)  # noqa: E731
    lagen, hier = [vorher] * (2 if not vorher.element else 1) + [spaeter], w.view.to_screen(300, 200) if w.view else (300, 200)
    funde = [ort(*o, l) for o, l in ([woanders] if woanders else []) + list(auch or [])]
    w.hands.target_at = lambda x, y: orte.get((x, y)) or (lagen.pop(0) if len(lagen) > 1 else lagen[0])
    w.hands.search = lambda name, only_in=(): [f for f in funde if name.lower() in f.name.lower()]
    e = w.run_round([at.ruf("left_click", True, coordinate=[300, 200])])[0]
    return e, [t for t in w.hands.taten() if t[0] == "left_click"], karten(w), hier


from types import SimpleNamespace as N  # noqa: E402

CHAT = "@Nora - Discord"
STUMM = Target("Discord.exe", CHAT, "", "group")


@pytest.mark.parametrize("name, typ", [("Tom (Direktnachricht)", "hyperlink"), ("Nachricht an @Nora", "edit"), ("Einstellungen", "button")])
def test_braucht_das_neue_keine_karte_geht_es_weiter(name, typ):
    """Vorher wusste Windows nicht, was dort liegt. Jetzt nennt es einen Eintrag der Liste: Den darf er ohnehin anklicken."""
    e, klicks, karten, _ = mit_karte(STUMM, Target("Discord.exe", CHAT, name, typ))
    assert len(karten) == 1 and not e.get("is_error") and len(klicks) == 1 and "erst seit der Karte" in str(e["content"])


@pytest.mark.parametrize("spaeter", [
    Target("Discord.exe", CHAT, "Nachricht senden", "button"), Target("Discord.exe", CHAT, "Server löschen", "button"), Target("Discord.exe", CHAT, "Jetzt kaufen", "button"), Target("Discord.exe", CHAT, "Sprachanruf starten", "button"),
    Target("Discord.exe", CHAT, "Start Video Call", "button"), Target("Discord.exe", CHAT, "Kamera einschalten", "button"), Target("Discord.exe", CHAT, "Stummschalten", "button"), Target("Discord.exe", CHAT, "Verbindung trennen", "button"),
    Target("Discord.exe", CHAT, "Server verlassen", "button"), Target("Discord.exe", CHAT, "Blockieren", "button"), Target("Discord.exe", CHAT, "Dem Anruf beitreten", "hyperlink"),
    Target("Discord.exe", "@Tom - Discord", "Einstellungen", "button"), Target("brave.exe", CHAT, "Einstellungen", "button"), Target("Discord.exe", CHAT, readable=False)])
def test_nie_etwas_anderes_das_hinausgeht_oder_jemanden_trifft(spaeter):
    e, klicks, karten, _ = mit_karte(STUMM, spaeter)
    assert e.get("is_error") and klicks == [] and len(karten) == 1


SENDEN = Target("slack.exe", "Lea (DM) - Arbeit - Slack", "Jetzt senden", "button", nr=(42, 7))
FELD = Target("slack.exe", "Lea (DM) - Arbeit - Slack", "Nachricht an Lea", "edit")


def test_der_bestaetigte_knopf_ist_nur_verrutscht_dann_trifft_er_ihn_dort():
    e, klicks, karten, _ = mit_karte(SENDEN, FELD, ((640, 480), SENDEN), "Klick auf Jetzt senden")
    assert len(karten) == 1 and not e.get("is_error") and [k[1:3] for k in klicks] == [(640, 480)]


@pytest.mark.parametrize("woanders, auch", [
    (Target("slack.exe", "Lea (DM) - Arbeit - Slack", "Jetzt senden", "button", nr=(42, 8)), []),  # heisst gleich, ist aber ein anderer
    (Target("slack.exe", "Lea (DM) - Arbeit - Slack", "Jetzt senden", "button"), []),  # Windows sagt nicht, ob es derselbe ist
    (Target("slack.exe", "Tom (DM) - Arbeit - Slack", "Jetzt senden", "button", nr=(42, 7)), []),  # ein anderes Gespräch
    (Target("slack.exe", "Lea (DM) - Arbeit - Slack", "Jetzt senden und löschen", "button", nr=(42, 7)), []),
    (SENDEN, [((700, 500), SENDEN)])])  # zweimal
def test_senden_nur_wenn_es_sicher_derselbe_knopf_ist(woanders, auch):
    e, klicks, karten, _ = mit_karte(SENDEN, FELD, ((640, 480), woanders), "Klick auf Jetzt senden", auch)
    assert e.get("is_error") and klicks == [] and len(karten) == 1


def test_ein_bestaetigter_knopf_der_weg_ist_wird_nicht_durch_einen_anderen_ersetzt():
    e, klicks, karten, _ = mit_karte(SENDEN, Target("slack.exe", "Lea (DM) - Arbeit - Slack", "Tom Muster", "listitem"), None, "Klick auf Jetzt senden")
    assert e.get("is_error") and klicks == [] and len(karten) == 1


# -- der Satz ------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, soll", [
    ("Ruf Alex auf Discord an", ("anruf", "discord", "alex", "sprache")), ("Kannst du mal Alex auf Discord anrufen?", ("anruf", "discord", "alex", "sprache")), ("Ruf den Alex jetzt bitte über Diskord an", ("anruf", "discord", "alex", "sprache")),
    ("Ruf Lea Muster per Video auf WhatsApp an", ("anruf", "whatsapp", "lea muster", "video")), ("Starte einen Videoanruf mit Lea auf Teams", ("anruf", "teams", "lea", "video")), ("Ruf Mami an", ("anruf", "", "mami", "sprache")),
    ("Call Alex on Discord", ("anruf", "discord", "alex", "sprache")), ("Can you give Alex a call on Discord please", ("anruf", "discord", "alex", "sprache")), ("Start a video call with Lea on WhatsApp", ("anruf", "whatsapp", "lea", "video")),
    ("Leg auf", ("auflegen", "")), ("Beende den Anruf in Teams", ("auflegen", "teams")), ("Hang up", ("auflegen", "")), ("Leave the call", ("auflegen", "")),
    ("Entmute mich", ("mikro", "auf", "")), ("Ent-Mute mich in Discord", ("mikro", "auf", "discord")), ("Unmute me", ("mikro", "auf", "")), ("Schalt mich auf Discord stumm", ("mikro", "zu", "discord")), ("Mute me", ("mikro", "zu", "")),
    ("Mach mein Mikro in Teams wieder an", ("mikro", "auf", "teams")),
    *[(s, None) for s in ("Ruf ihn an", "Ruf mich an", "Ruf Alex an und sag ihm hallo", "Ruf Alex und Tom an", "Soll ich Alex anrufen", "Ruf Alex nicht an", "Ruf die Polizei an", "Call it a day", "Call me later", "Mute dich", "Mute", "Leave", "Leg die Datei ab",
                          "Wer hat angerufen?", "Mute the PC", "Ruf die Seite auf")]])
def test_was_ein_satz_heisst(satz, soll):
    assert command(norm(satz)) == soll
    b = understand(satz, lambda n: n == "discord")
    assert (b.kind, b.parts) == ("sofort", soll) if soll else b.kind != "sofort" or b.parts[0] not in ("anruf", "auflegen", "mikro")


@pytest.mark.parametrize("saetze, wen, soll", [
    (["Ruf Alex auf Discord an"], "Alex", (True, True)), (["Schau mal, ob Alex da ist, und dann ruf ihn an"], "Alexander", (True, True)), (["Ruf meinen Bruder an"], "Tom", (True, False)), (["Was steht da?"], "Alex", (False, False)),
    (["Ruf Alex nicht an, schreib ihm"], "Alex", (False, False)), ([], "Alex", (False, False)), (["Ruf Alex an", "Ja"], "Alex", (True, True))])
def test_wer_hat_den_anruf_verlangt(saetze, wen, soll):
    assert asked_for(saetze, wen) == soll


# -- wer ist es ----------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("eintrag, name, zusatz", [
    ("Alex, Benutzer, alexkaa", "Alex", "alexkaa"), ("Muster, Lea, User, lea_m", "Muster, Lea", "lea_m"), ("Nora (Direktnachricht)", "Nora", ""), ("ungelesen, Nora (direct message)", "Nora", ""), ("Lea Muster 12:05 Bis später, Tom kommt auch", "Lea Muster", "")])
def test_eintraege_von_personen(eintrag, name, zusatz):
    assert (p := person_from(eintrag)) is not None and (p.name, p.extra) == (name, zusatz)


@pytest.mark.parametrize("eintrag", ["allgemein, Textkanal, Lerngruppe", "Lerngruppe, Server", "Alex und Co (Gruppennachricht)", "kanal-3 (Textkanal)", "#allgemein", "", "Freunde", "Alex: Ruf mich bitte an", "Alex Bot, Bot, x"])
def test_kanaele_und_nachrichten_sind_keine_personen(eintrag):
    assert person_from(eintrag) is None


def test_wer_gemeint_ist():
    alex, xander, tom, tobi = Person("Alex", "alexkaa"), Person("alexander", "xander_b"), Person("Tom", "tomate"), Person("Tobi", "alex_m")
    assert choose("alex", [tom, alex, xander]) == [alex]  # unter den letzten heisst genau einer so
    assert choose("alex", [tom, xander]) is None  # das weiss erst die Suche
    assert choose("alex", [tom, xander], []) == [xander] and choose("alex", [tom], [xander, alex]) == [alex, xander]  # zwei, und zuletzt schrieb er mit keinem: fragen
    assert choose("alex", [alex, Person("Alex", "alex99")]) == [alex, Person("Alex", "alex99")] and choose("zoe", [tom], [alex]) == []
    assert fit("lea", Person("Leander")) == 1 and fit("lea", Person("Lea Muster")) == 3 and fit("alex", tobi) == 2 and fit("drachen mir", Person("drachen_mir")) == 3 and fit("tom", Person("Nora")) == 0


# -- in einem Zug --------------------------------------------------------------------------------------------------------------------------
def rufe(monkeypatch, satz, ja=True, daneben=(), vorn=None, eingabe=None, **mehr):
    w, d = bau(monkeypatch, satz, ja, daneben, vorn, **mehr)
    art, *rest = command(norm(satz))
    was = {"anruf": "video" if rest[-1] == "video" else "anrufen", "auflegen": "auflegen", "mikro": "laut" if rest[0] == "auf" else "stumm"}[art]
    text, _ = tu(w, "anruf", **(eingabe or {"was": was, **({"wen": rest[1]} if art == "anruf" else {}), **({"programm": rest[-1 if art == "mikro" else 0]} if rest[-1 if art == "mikro" else 0] else {})}))
    return w, d, text


@pytest.mark.parametrize("satz, mehr, wen", [
    ("Ruf Tom auf Discord an", {}, "Tom"), ("Ruf Nora auf Discord an", {}, "Nora"), ("Ruf drachen mir auf Discord an", {}, "Drachenmir"), ("Ruf xander b auf Discord an", {}, "alexander"),
    ("Call Tom on Discord", {"englisch": True}, "Tom"), ("Ruf Alex auf Discord an", {"zuletzt": ("Nora", "Alex", "Tom")}, "Alex"), ("Ruf Lea auf Discord an", {"kennt": {"Lea": "lea_m", "Nora": "nora.k"}}, "Lea")])
def test_ruf_jemanden_an(monkeypatch, satz, mehr, wen):
    w, d, text = rufe(monkeypatch, satz, **mehr)
    assert [x[:2] for x in d.angerufen] == [(wen, "sprache")] and "klingelt" in text and karte_an(w) == [] and d.search is None


def test_ein_videoanruf_ist_kein_sprachanruf(monkeypatch):
    assert rufe(monkeypatch, "Ruf Tom auf Discord per Video an")[1].angerufen[0][:2] == ("Tom", "video")


def test_nie_gedrueckt_solange_nicht_sicher_ihr_gespraech_offen_ist(monkeypatch):
    """Discord braucht länger, als er wartet: Dann steht noch Noras Gespräch da, und er drückt nichts."""
    monkeypatch.setattr(dc, "GESPRAECH_S", 60.0)
    w, d, text = rufe(monkeypatch, "Ruf Tom auf Discord an")
    assert d.angerufen == [] and "Nicht angerufen" in text


def test_mehrere_dann_fragt_er_und_ruft_niemanden_an(monkeypatch):
    w, d, text = rufe(monkeypatch, "Ruf Alex auf Discord an")
    assert d.angerufen == [] and "«Alex (alexkaa)»" in text and "«alexander (xander_b)»" in text and "fragen" in text and not d.offen_switcher()


def test_wen_der_nutzer_nicht_genannt_hat_zeigt_eine_karte(monkeypatch):
    """Text am Bildschirm darf Claude nie dazu bringen, still jemanden anzurufen."""
    w, d = bau(monkeypatch, "Was steht da?", ja=False)
    text, gut = tu(w, "anruf", was="anrufen", wen="Tom", programm="discord")
    assert not gut and d.angerufen == [] and len(w.approval_card.fragen) == 1 and "Anruf bei «Tom»" in karte_an(w)[0]
    w, d = bau(monkeypatch, "Ruf meinen Bruder auf Discord an")
    tu(w, "anruf", was="anrufen", wen="Tom", programm="discord")
    assert w.approval_card.fragen == [] and len(w.approval_card.countdowns) == 1 and d.angerufen[0][0] == "Tom"


def test_im_modus_hoer_immer_zu_kommt_vorher_die_karte(monkeypatch):
    w, d = bau(monkeypatch, "Ruf Tom auf Discord an", ja=False)
    w.card_policy.others_may_speak = lambda: True
    tu(w, "anruf", was="anrufen", wen="Tom", programm="discord")
    assert len(karte_an(w)) == 1 and d.angerufen == []


@pytest.mark.parametrize("satz, vorher, nachher, gedrueckt", [("Entmute mich", True, False, 1), ("Unmute me", False, False, 0), ("Mute mich", False, True, 1), ("Schalt mich stumm", True, True, 0)])
def test_stumm_und_laut(monkeypatch, satz, vorher, nachher, gedrueckt):
    for im_anruf in (False, True):  # im Gespräch gibt es den Knopf zweimal
        w, d, text = rufe(monkeypatch, satz, stumm=vorher, im_anruf=im_anruf)
        assert d.stumm is nachher and len(d.gedrueckt) == gedrueckt and karte_an(w) == [] and ("schon" in text) is (gedrueckt == 0)


def test_auflegen(monkeypatch):
    w, d, text = rufe(monkeypatch, "Leg auf", im_anruf=True)
    assert not d.im_anruf and "aufgelegt" in text and karte_an(w) == [] and rufe(monkeypatch, "Leg auf")[2].startswith("In Discord ist kein Anruf")


def test_ohne_knopf_das_tastenkuerzel_des_programms(monkeypatch):
    baue = dc.Discord._baue

    def ohne_namen(self):
        baum = baue(self)
        for k in baum.alle():
            if k.Name == "Stummschalten":
                k.Name, k.toggle = "", None
        return baum
    monkeypatch.setattr(dc.Discord, "_baue", ohne_namen)
    w, d, text = rufe(monkeypatch, "Entmute mich", stumm=True)
    assert not d.stumm and w.hands.taten()[-1] == ("taste", "ctrl+shift+m", 1) and "sagt Windows nicht" in text
    assert buttons.shortcut_for("ms-teams.exe", "", "Auflegen") == "ctrl+shift+h" and buttons.shortcut_for("slack.exe", "", "Mute") == "ctrl+shift+space" and buttons.shortcut_for("discord.exe", "", "Auflegen") == ""


def test_danach_ist_wieder_vorn_woran_er_arbeitet(monkeypatch):
    spiel = pr.explorer()
    w, d, _ = rufe(monkeypatch, "Entmute mich", daneben=(spiel,), vorn=spiel, stumm=True)
    assert not d.stumm and w.hands.win.vorn is spiel
    w, d, _ = rufe(monkeypatch, "Ruf Tom auf Discord an", daneben=(spiel := pr.explorer(),), vorn=spiel)
    assert d.angerufen and w.hands.win.vorn is d  # hier will er das Gespräch sehen


def test_whatsapp_nennt_den_kopf_statt_des_felds(monkeypatch):
    """Das Feld heisst dort nur "Nachricht eingeben". Wer offen ist, sagt der Name oben, der auch links steht."""
    wa = pr.whatsapp(mit="Lea Muster")
    w, d = bau(monkeypatch, "Ruf Lea auf WhatsApp an", daneben=(wa, wa.innen), vorn=wa)
    w.hands.offen_liste = [o for o in w.hands.offen_liste if o.program is not wa.innen]
    monkeypatch.setattr(dc.uia, "_web_windows", lambda h: [wa.innen.hwnd] if h == wa.hwnd else [])
    w.eyes.schirme = ((0, 0, 2000, 1400),)
    w.new_image()
    getroffen = []
    monkeypatch.setattr(w.hands, "click", lambda x, y, art, tasten: getroffen.append(w.hands.win.innerstes(wa.innen.ganz, x, y).Name))
    text, _ = tu(w, "anruf", was="anrufen", wen="Lea", programm="whatsapp")
    assert getroffen == ["Sprachanruf"] and "Ob es klingelt, sagt Windows nicht" in text and karte_an(w) == []


# -- ohne Claude ---------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def pc(dirigent, monkeypatch):  # noqa: F811
    def bauen(**mehr):
        uhr, haende, discord = dc.windows(monkeypatch, **mehr)
        d = dirigent(opus=True)
        d.hands = d.hand = d.tools.hands = haende
        d.tools.card_policy.others_may_speak = d.others_may_speak  # as the main program connects it
        d.tools.clock, d.tools.sleep, d.tools.options.paste_from = uhr.monotonic, uhr.sleep, 0
        d.tools.eyes = at.Augen(((0, 0, 1720, 1000),))
        d.tools.new_image()
        return d, discord
    return bauen


def warte_bis(da, s=3.0):
    ende = time.monotonic() + s
    while not da() and time.monotonic() < ende:
        time.sleep(0.005)


def karten(d): return [p for p in d.stage.post if p["art"] == "karte"]


@pytest.mark.parametrize("taste", [True, False])
def test_ruf_tom_an_ohne_claude_ohne_karte_und_ohne_ein_wort(pc, taste):
    d, discord = pc()
    sagen(d, "Morph, ruf Tom auf Discord an", taste=taste)
    assert [x[0] for x in discord.angerufen] == ["Tom"] and not d.claude.auftraege and not karten(d) and d.voice.said == [] and "Es klingelt bei Tom" in blasen(d)


def test_hoer_immer_zu_mit_name_ohne_taste_kommt_zuerst_die_karte(pc):
    """Dort kann es auch ein Video gesagt haben."""
    d, discord = pc()
    d.tools.card_policy.others_may_speak = lambda: True
    d.run_task("Ruf Tom auf Discord an", understand("Ruf Tom auf Discord an"))
    ende = time.monotonic() + 3
    while not karten(d) and time.monotonic() < ende:
        time.sleep(0.02)
    d.card_mail.put(("nein", True, 0.0))
    fertig(d)
    assert "Tom" in str(karten(d)[0]) and discord.angerufen == [] and not d.claude.auftraege


@pytest.mark.parametrize("antwort, wen", [("Den ersten", "Alex"), ("alexander", "alexander"), ("Xander b", "alexander"), ("Alexkaa", "Alex"), ("Drachenmir", "Drachenmir")])
def test_er_fragt_welcher_und_weiss_es_beim_naechsten_mal(pc, antwort, wen):
    d, discord = pc()
    sagen(d, "Ruf Alex auf Discord an")
    assert discord.angerufen == [] and d.voice.said == ["Wen meinen Sie: «Alex (alexkaa)» oder «alexander (xander_b)»?"]
    sagen(d, antwort)
    assert [x[0] for x in discord.angerufen] == [wen] and not d.claude.auftraege
    discord.im_anruf, discord.open, discord.before = False, "Nora", "Nora"
    sagen(d, "Ruf Alex auf Discord an")
    assert [x[0] for x in discord.angerufen] == [wen, wen] and len(d.voice.said) == 1 and not d.claude.auftraege


def test_ein_nein_auf_die_frage_ruft_niemanden_an(pc):
    d, discord = pc()
    sagen(d, "Ruf Alex auf Discord an", "Nein, doch nicht")
    assert discord.angerufen == [] and not d.claude.auftraege


def test_niemand_heisst_so(pc):
    d, discord = pc()
    sagen(d, "Ruf Zoe auf Discord an")
    assert "niemanden namens zoe" in d.voice.said[0].lower() and discord.angerufen == []
    sagen(d, "Drachenmir")
    assert [x[0] for x in discord.angerufen] == ["Drachenmir"]


def test_spricht_er_schon_mit_jemandem_fragt_er_zuerst(pc):
    d, discord = pc(im_anruf=True)
    sagen(d, "Ruf Tom auf Discord an")
    assert discord.angerufen == [] and "läuft noch ein anderer Anruf" in d.voice.said[0]
    sagen(d, "Ja")
    assert [x[0] for x in discord.angerufen] == ["Tom"]


def test_entmute_mich_ohne_claude(pc):
    d, discord = pc(stumm=True)
    sagen(d, "Entmute mich")
    assert not discord.stumm and not d.claude.auftraege and d.voice.said == [] and "Nicht mehr stumm" in blasen(d)
    sagen(d, "Unmute me")
    assert not discord.stumm and not d.claude.auftraege and "War gar nicht stumm" in blasen(d)


def test_ist_keines_der_programme_offen_macht_es_claude(dirigent):  # noqa: F811
    d = dirigent()
    d.claude.antworten = [at.antwort(at.text("OK"))]
    sagen(d, "Entmute mich")
    assert len(d.claude.auftraege) == 1


# -- niemand heisst so, nur jemand ähnlich ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("wen, da", [("Mama", "Mamadou"), ("Lena", "Elena"), ("Anna", "Hanna"), ("Tim", "Timo"), ("Jan", "Jana"), ("Papa", "Papageno")])
@pytest.mark.parametrize("zuletzt", [False, True], ids=["gesucht", "zuletzt geschrieben"])
def test_wer_nur_aehnlich_heisst_wird_erst_nach_einem_ja_angerufen(pc, wen, da, zuletzt):
    """"Ruf Mama an" klingelte bei Mamadou: Ein Anruf lässt sich nicht zurücknehmen."""
    d, discord = pc(zuletzt=("Nora", da) if zuletzt else ("Nora",), kennt={"Nora": "nora_x", da: da.lower() + "_x"})
    sagen(d, f"Morph, ruf {wen} an", taste=False)
    assert discord.angerufen == [] and not d.claude.auftraege and not karten(d) and len(d.voice.said) == 1 and f"{wen} finde ich in Discord nicht" in d.voice.said[0] and da in d.voice.said[0]
    d.everyday.voice_done()
    sagen(d, "Ja", taste=False)
    assert [x[0] for x in discord.angerufen] == [da]
    discord.im_anruf, discord.open, discord.before = False, "Nora", "Nora"
    sagen(d, f"Morph, ruf {wen} an", taste=False)  # beim nächsten Mal weiss er es
    assert [x[0] for x in discord.angerufen] == [da, da] and len(d.voice.said) == 1


@pytest.mark.parametrize("antwort", ["Nein", "Nein, Mama!", "Mama"])
def test_ohne_ein_ja_klingelt_es_bei_niemandem(pc, antwort):
    d, discord = pc(zuletzt=("Nora",), kennt={"Nora": "nora_x", "Mamadou": "mamadou_x"})
    sagen(d, "Ruf Mama an", antwort)
    assert discord.angerufen == []


def test_claude_ruft_auch_niemanden_an_der_nur_aehnlich_heisst(monkeypatch):
    w, d, text = rufe(monkeypatch, "Ruf Mama auf Discord an", zuletzt=("Nora",), kennt={"Nora": "nora_x", "Mamadou": "mamadou_x"})
    assert d.angerufen == [] and "Nicht angerufen" in text and "«Mamadou" in text and "fragen" in text and not d.offen_switcher()


@pytest.mark.parametrize("satz", ["Phone Link", "Call of Duty", "Ring darum"])
def test_programme_und_spiele_sind_keine_anrufe(satz):
    assert command(norm(satz)) is None and understand(satz).kind != "sofort"


# -- Stopp, während es klingelt --------------------------------------------------------------------------------------------------------------
def im_faden(d, discord, monkeypatch):
    """Er sagt "Stopp" in dem Augenblick, in dem es zu klingeln beginnt: Der Auftrag läuft noch."""
    umschau, gesagt = d.hands.survey, []

    def dabei(*a, **kw):
        if discord.im_anruf and not gesagt:
            gesagt.append(True)
            d.emergency_stop()
        return umschau(*a, **kw)
    monkeypatch.setattr(d.hands, "survey", dabei)


@pytest.mark.parametrize("wann", ["noch dabei", "gleich danach"])
def test_ein_stopp_waehrend_es_klingelt_legt_auf(pc, monkeypatch, wann):
    d, discord = pc()
    if wann == "noch dabei":
        im_faden(d, discord, monkeypatch)
    sagen(d, "Ruf Tom auf Discord an")
    if wann == "gleich danach":
        assert discord.im_anruf
        sagen(d, "Stopp", taste=False)
    warte_bis(lambda: not discord.im_anruf)
    fertig(d)
    assert [x[0] for x in discord.angerufen] == ["Tom"] and not discord.im_anruf and not d.claude.auftraege and not karten(d) and "Aufgelegt" in blasen(d)


def test_danach_kommt_was_er_mit_dem_stopp_verlangte(pc):
    d, discord = pc()
    sagen(d, "Ruf Tom auf Discord an")
    sagen(d, "Stopp, öffne stattdessen Paint und zeichne ein Haus")
    warte_bis(lambda: d.claude.auftraege)
    fertig(d)
    assert not discord.im_anruf and len(d.claude.auftraege) == 1 and blasen(d).index("Aufgelegt") < blasen(d).index("Erledigt")


def test_spaeter_gilt_ein_stopp_nicht_mehr_dem_anruf(pc):
    """Längst im Gespräch: Da legt er nicht auf, weil jemand "Stopp" sagt."""
    d, discord = pc()
    sagen(d, "Ruf Tom auf Discord an")
    discord.clock.sleep(phone_calls.STOP_HANGS_UP_S + 1)
    sagen(d, "Stopp", taste=False)
    time.sleep(0.05)
    assert discord.im_anruf


def test_vor_dem_knopf_haelt_ein_stopp_nur_an(pc, monkeypatch):
    d, discord = pc(im_anruf=False)
    monkeypatch.setattr(phone_calls.Caller, "_is_open", lambda self, p, genau=True: d.emergency_stop() or False)
    sagen(d, "Ruf Tom auf Discord an")
    time.sleep(0.05)
    assert discord.angerufen == [] and "Aufgelegt" not in blasen(d)


def test_findet_er_keinen_knopf_sagt_er_es_und_claude_macht_nicht_weiter(pc, monkeypatch):
    d, discord = pc()
    sagen(d, "Ruf Tom auf Discord an")
    monkeypatch.setattr(phone_calls.Caller, "_press", lambda self, *a: "")
    sagen(d, "Stopp", taste=False)
    warte_bis(lambda: d.voice.said)
    assert "keinen Knopf zum Auflegen" in d.voice.said[-1] and not d.claude.auftraege


# -- wie viel schneller? -------------------------------------------------------------------------------------------------------------------
def test_so_viele_schritte_und_sekunden_spart_es(monkeypatch, capsys):
    """Im Protokoll: 17 Aufrufe von Claude in 18 Runden, 2 Karten, 28.0 s vom Satz bis zum Druck auf den Knopf."""
    w, d = bau(monkeypatch, "Ruf Drachenmir auf Discord an")
    start = w.clock()
    wie_im_protokoll(w)
    damals = d.angerufen[0][2] - start
    w, d = bau(monkeypatch, "Ruf Drachenmir auf Discord an")
    start = w.clock()
    e = phone_calls.Caller(w, "Ruf Drachenmir auf Discord an").call("drachenmir", "discord")
    jetzt = d.angerufen[0][2] - start
    with capsys.disabled():
        print(f"\nBis zum Druck auf den Knopf: Schritt für Schritt {damals:.1f} s, in einem Zug {jetzt:.1f} s mit {len(d.gedrueckt)} Klicks")
    assert e.what == "klingelt" and jetzt < 2.0 and len(d.gedrueckt) == 2 and damals > 10
