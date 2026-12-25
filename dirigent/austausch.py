"""Im Austausch bauen: Schritt für Schritt vor seinen Augen, und er darf jederzeit hineinreden (seit 0.9.2).

Drei Dinge, die zusammengehören:
- Schritte: die eine Liste dessen, was Morph zuletzt sichtbar getan hat, und wie er es zurücknimmt: Zeichnung, Text, Dateien, Fenster, sonst Strg+Z. Die Wege zurück gab es schon
  einzeln (dateien.zurueck, textaendern.zurueck, wische); hier steht, welcher davon gerade der richtige ist. Was sich nicht sicher zurücknehmen lässt, steht auch darin und sagt es: Sonst nähme
  "das davor war besser" etwas Älteres weg.
- Austausch: solange sie zusammen bauen, zählt auch, was er ohne seinen Namen hineinruft. Zusammen heisst: Er hat es gesagt (Claude versteht das und meldet es mit dem Werkzeug `austausch`),
  oder "Hör immer zu" ist an. Es zählt nur, solange ein Auftrag läuft oder kurz danach, nie aus dem eigenen Lautsprecher und nie, wenn am PC etwas zu hören ist. Ob der Satz wirklich zum
  letzten Schritt passt, entscheidet Claude, nicht eine Liste von Wörtern; die kurze Liste hier spart nur Zeit (HALT). Im Zweifel baut er weiter.
- Wer hineinredet, bekommt Raum: Vor dem nächsten Schritt wartet er kurz, bis der Satz da ist. Und Claude erfährt, was zu sehen war, als der Satz begann. Sonst nähme er bei schnellen Schritten
  den falschen zurück.
- Wer nicht nachkommt, bekommt zu jedem Schritt einen kurzen Satz, was und warum. Er wird gesprochen, der Schritt erscheint dazu, und der
  nächste Satz wartet, bis dieser ausgesprochen oder gelesen ist. Auf Zuruf (Claude versteht es, erklaeren) oder immer ([versuche] erklaeren).

Ein Zwischenruf ohne Namen gibt nie ein Recht: Der Auftrag verliert damit die der Taste (alltag._ohne_rechte), und seine Worte gelten nie als verlangt oder diktiert (werkzeuge.hoere).

Warum es Schlag auf Schlag geht: Claude Code führt jeden Aufruf aus, sobald er geschrieben ist, und fragt Claude erst nach dem letzten. Mehrere kleine Schritte in einer Antwort
kosten darum nur das Schreiben, jeder in einer eigenen Antwort dagegen eine ganze Runde. Gemessen mit dem echten Claude (24.12., Opus 5.6, nachgebauter Desktop): Vorher schrieb er einen
Abschnitt und fragte dann, ob es weitergehen soll. Darum steht in SCHEMA so deutlich, dass er das nicht tut.

Ausgeschaltet ([versuche] austausch = false) lädt niemand diese Datei.
"""
from __future__ import annotations

import collections
import re
import threading
import time
from dataclasses import dataclass, replace

from . import rufwache
from .pfoertner import ERLAUBT, Lage, gesperrt, pruefe
from .texte import T

MERKT = 20  # so viele Schritte zurück weiss er noch
LANG_WORTE = 14  # ein Zwischenruf ist kurz; was länger ist, erzählt wohl jemand jemandem
BLEIBT_S = 120.0  # beginnt der nächste Auftrag so bald danach, bauen sie weiter zusammen
AUSREDEN_S, WIEDER_S = 3.5, 6.0  # so lange lässt er ihn vor dem nächsten Schritt ausreden; galt es nicht ihm, wartet er danach so lange nicht nochmals
SIEHT_S = 0.4  # so lange braucht ein Mensch, um etwas zu sehen und den Mund aufzumachen: Was jünger ist, meint er noch nicht
BLIND_S = 60.0  # wo Windows den Text nicht hergibt, drückt er Strg+Z nur so lange nach dem Tippen
LUFT_S = 0.35  # so lange ist es nach einem Satz still, bevor der nächste Schritt erklärt wird
GLEICH_S = 45.0  # so alt darf ein Schritt sein, den ein Zwischenruf noch meint
SATZ = "\n- Baut er etwas mit Ihnen zusammen («wir», «Stück für Stück»): `austausch` in Ihrer ersten Antwort, und gleich weiterbauen, ohne auf ein Ja zu warten."

SATZ_S = 14.0  # länger wartet kein Schritt auf den Satz davor
ERKLAERT = ("Bauen Sie etwas auf, will er mitkommen: vor jedem Schritt, in derselben Antwort, `austausch` mit satz (höchstens 14 Wörter: was jetzt kommt und vor allem warum), dann der Schritt. "
            "Der erste Satz mit dem ersten Schritt, mehrere Paare hintereinander in einer Antwort.")

SCHEMA = {
    "name": "austausch",
    "description": "Mit dem Nutzer zusammen etwas aufbauen: an der Tafel, einen Text, eine Folie. zusammen: true, in derselben Antwort wie Ihr erster Schritt, wenn er gemeinsam mit Ihnen baut («wir», «zusammen», «Stück für "
    "Stück», «ich sag dann, was ich davon halte»): Dann gilt auch, was er ohne Ihren Namen hineinruft. false, wenn er wieder allein weitermacht. "
    "So bauen Sie dann: Jeder Schritt ist klein, ein eigener Aufruf und gleich zu sehen: an der Tafel `zeichne` mit einer Form (nicht `erklaere`), im Text ein Absatz je `type`, auf der Folie ein Feld. "
    "An einem Netz, einer Liste oder Tabelle weiterbauen: dieselbe form und derselbe name mit dazu: true und nur dem, was neu ist (die neuen knoten und kanten); alles andere bleibt und muss nicht nochmals geschrieben werden. "
    "Schreiben Sie drei bis fünf solche Aufrufe hintereinander in dieselbe Antwort: Jeder erscheint, während Sie den nächsten schreiben. Dann gleich die nächsten, bis das Ganze "
    "steht. Nie nach einem Teil fragen, ob es weitergehen soll: Er meldet sich, wenn ihm etwas nicht passt. Ein halber Satz am Anfang genügt. "
    "Ein Bild mit `bild_einfuegen` halten Sie einfach, höchstens ein Dutzend Formen: Solange Sie daran schreiben, sieht er nichts. "
    "zurueck: so viele Ihrer letzten sichtbaren Schritte nimmt das Programm zurück, egal was es war (Zeichnung, Text, Dateien, Fenster, sonst Strg+Z). Meist 1, wenn er sagt, das sei nichts gewesen oder davor sei es besser "
    "gewesen; in derselben Antwort machen Sie es anders und bauen weiter. Will er es nur anders (grösser, rot, kürzer), ändern Sie genau diesen Schritt, ohne ihn zurückzunehmen. "
    "erklaeren: true, wenn er mitkommen will («erklär dabei, was du machst», «nicht so schnell»), false, wenn nicht mehr. Dann rufen Sie vor jedem Schritt, in derselben Antwort, `austausch` mit satz auf: ein Satz mit "
    "höchstens 14 Wörtern, was jetzt kommt und vor allem warum. Das Programm spricht ihn, der Schritt erscheint dazu, und das Weitere wartet von selbst, bis er ausgesprochen ist.",
    "input_schema": {"type": "object", "properties": {"zusammen": {"type": "boolean"}, "zurueck": {"type": "integer"}, "erklaeren": {"type": "boolean"}, "satz": {"type": "string"}}, "required": [], "additionalProperties": False},
}

# Woran man an der Tafel stückweise weiterbaut. Nur mit dem Experiment steht das Feld dazu im Schema von `zeichne` (werkzeuge.austausch_schalten)
LISTEN = ("knoten", "kanten", "eintraege", "werte", "zeilen", "zellen", "zeiger", "kurven", "marken", "teile")


def zusammengefuegt(alt: dict, neu: dict) -> dict:
    """Die Form, wie sie dasteht, und was dazukommt. Was denselben Namen oder dieselbe id hat, wird ersetzt, alles andere hinten angefügt."""
    aus = {**{k: w for k, w in alt.items() if k != "hervor"}, **{k: w for k, w in neu.items() if k not in LISTEN}}
    kennung = lambda x: str(x.get("id") or x.get("name") or "").lower() if isinstance(x, dict) else ""  # noqa: E731
    for k in LISTEN:
        if k not in neu:
            continue
        liste = list(alt.get(k) or [])
        for x in neu[k] or []:
            stelle = next((i for i, y in enumerate(liste) if kennung(x) and kennung(x) == kennung(y)), None)
            liste = [*liste, x] if stelle is None else [*liste[:stelle], x, *liste[stelle + 1:]]
        aus[k] = liste
    return aus


# Klar zum letzten Schritt gesagt: Dann beginnt der nächste gar nicht erst. Nur eine Abkürzung: Alles andere kommt mit dem nächsten Ergebnis ohnehin zu Claude
HALT = re.compile(r"^(?:\w+\s+)?(?:nein|nee?|nö|falsch|halt|moment|warte|no|nope|wrong|wait)\b|^(?:\w+\s+){0,3}(?:nicht\s+(?:so|das|die|den)|so\s+nicht|anders|zurück|weg|besser|not\s+(?:like\s+)?that|undo|back|better)\b|"
                  r"^(?:\w+\s+){0,5}(?:grösser|größer|kleiner|dicker|dünner|kürzer|länger|bigger|larger|smaller|shorter|longer|(?:zu|too)\s+\w+)\b", re.I)
# Und ebenso klar, dass es weg soll: Eine Zeichnung nimmt das Programm dann gleich selbst zurück. Mit dem echten Claude dauerte es sonst bis zu sechs Sekunden, bis man etwas davon sah
WEG = re.compile(r"\b(?:davor|vorher|vorhin|before)\b.*\b(?:besser|schöner|gut|better|nicer)\b|\b(?:besser|schöner|better|nicer)\b.*\b(?:davor|vorher|vorhin|before)\b|"
                 r"\b(?:nimm|mach|tu|take|make)\s+(?:\w+\s+){0,3}(?:weg|zurück|rückgängig|back|away)$|^(?:\w+\s+){0,2}(?:zurück|weg\s+damit|undo(?:\s+that)?)$", re.I)
_DAS_LETZTE = re.compile(r"\b(?:das|es|den|die|that|this|it)\b", re.I)
_ALLES = re.compile(r"\b(?:alles|all|everything|tafel|board|wisch\w*|wipe|clear|zeichnung(?:en)?)\b", re.I)

SCHREIBT = frozenset({"winword.exe", "powerpnt.exe", "excel.exe", "onenote.exe", "wordpad.exe", "mspaint.exe", "notepad.exe", "notepad++.exe", "code.exe", "cursor.exe", "soffice.bin", "obsidian.exe", "figma.exe"})
_AENDERT = frozenset({"return", "enter", "backspace", "delete", "ctrl+v", "ctrl+x", "ctrl+b", "ctrl+i", "ctrl+u", "ctrl+m", "ctrl+d", "tab", "shift+return", "ctrl+return"})  # Tasten, die in einem Dokument etwas ändern
_KLICKT_NUR_HIN = frozenset({"edit", "document", "pane", "group", "text", "custom", "window", "image", "tabitem", "tab", ""})  # dort steht nach dem Klick nur der Cursor woanders
_STUMM = frozenset({"scroll", "mouse_move", "hold_key", "screenshot", "zoom", "austausch", "stand", "vorlesen", "zeige", "fuehre", "erklaere", "gespraech", "freigabe", "wait", "warte_bis"})  # nichts, was man zurücknähme
_KLICKS = frozenset({"left_click", "double_click", "triple_click", "right_click", "middle_click", "klick_element"})


@dataclass(eq=False)
class Schritt:
    art: str  # zeichnung, text, datei, fenster, tasten, fest (lässt sich nicht sicher zurücknehmen)
    was: str  # für Claude, kurz: «Router»
    zurueck: object  # () -> Satz für Claude; bei "fest" der Grund, warum nicht
    wann: float
    auftrag: int  # Nummer des Auftrags (taten.von_claude)
    sieht: bool = False  # danach braucht Claude ein Bild, um zu prüfen, ob es stimmt


def _kurz(text: str, n: int = 40) -> str:
    from .taten import einzeilig
    t = einzeilig(text, n + 1)
    return f"«{t[:n]}{'…' if len(t) > n else ''}»"


class Schritte:
    """w: werkzeuge.Werkzeuge. Gemeldet wird in werkzeuge.fuehre_aus, also auch, was feste Befehle über die Werkzeuge tun. Andere Teile melden mit merke()."""

    def __init__(self, w, uhr=time.monotonic):
        self.w, self.uhr = w, uhr
        self.liste: collections.deque[Schritt] = collections.deque(maxlen=MERKT)
        self._nimmt = False  # nimmt gerade etwas zurück: Das ist selbst kein Schritt
        self._roh: dict[str, dict] = {}  # Name -> die Form, wie Claude sie schrieb: Daran baut er mit dazu: true weiter
        self._gerade: list[dict] = []
        self._neue_nr: dict[str, str] = {}
        self.schon = ""  # was das Programm auf einen Zwischenruf hin selbst wegnahm: Nimmt Claude es dann auch noch zurück, ginge sonst ein Schritt zu viel
        self._sperre = threading.RLock()  # zurück geht es auch aus dem Faden, der seinen Satz verteilt, während Claude schon den nächsten Schritt schickt

    # -- gemeldet ------------------------------------------------------------------------------------------------------------
    def merke(self, art: str, was: str, zurueck, sieht: bool = False) -> None:
        """Für jeden, der etwas Sichtbares tut und weiss, wie man es zurücknimmt. zurueck: () -> Satz für Claude, oder ein Text, warum es nicht geht (art "fest")."""
        with self._sperre:
            if not self._nimmt:
                self.schon = ""
                self.liste.append(Schritt(art, was, zurueck, self.uhr(), self.w.taten.von_claude, sieht))

    def bild(self) -> list[tuple[float, float, dict]]:
        """Was jetzt gezeichnet dasteht, als eigene Kopie: Eine Form ändert sich an Ort und Stelle."""
        with self.w._tafel_sperre:
            return [(seit, dauer, dict(f)) for seit, dauer, f in self.w.zeichnungen if "marke" not in f and f.get("nr")]

    def vor(self, name: str, vorgezogen=None):
        """Vor einer Handlung: was man wissen muss, um sie zurückzunehmen. Kostet nichts, was sie nicht ohnehin täte."""
        if name in _STUMM:
            return None
        try:
            with self._sperre:
                return None if self._nimmt else self._vor(name, vorgezogen)
        except Exception as e:  # nur die Merkliste: Die Handlung selbst geht vor
            self.w.protokoll.schreibe("fehler_schritte", grund=repr(e)[:200])
            return None

    def _vor(self, name: str, vorgezogen):
        if name in ("zeichne", "wische"):
            davor = getattr(vorgezogen, "davor", None)  # Claude schreibt noch, und ein Teil steht schon (mitzeichnen.py)
            return davor if davor is not None else self.bild()
        if name in ("fenster", "ordne", "oeffne", "webseite"):
            h = self.w.haende
            return [f for f in h.fenster() if hasattr(f, "hwnd")], getattr(h, "vorn_merken", lambda: None)()
        return None

    def ganz(self, formen: list[dict]) -> list[dict]:
        """Vor dem Zeichnen: Aus "nur das Neue" (dazu: true) wird die ganze Form. Steht nichts mehr unter diesem Namen, ist es eine neue."""
        da = {str(f.get("name") or "").lower() for _, _, f in self.w._ohne_verblasste()}
        aus = []
        for f in formen:
            g, name = {k: w for k, w in f.items() if k != "dazu"}, str(f.get("name") or "").lower()
            alt = self._roh.get(name)
            if f.get("dazu") is True and name in da and alt is not None and alt["form"] == g["form"] != "modell":
                g = zusammengefuegt(alt, g)
            aus.append(g)
        self._gerade = aus
        return aus

    def nach(self, name: str, daten: dict, davor, inhalt=None) -> None:
        if name in _STUMM:
            return
        with self._sperre:
            if not self._nimmt:
                self._merke_schritt(name, daten or {}, davor)

    def _merke_schritt(self, name: str, d: dict, davor) -> None:
        getan = getattr(self, "_" + {"zeichne": "zeichnung", "wische": "zeichnung", "ordne": "fenster", "webseite": "oeffne", "ausschnitt": "bild_ein", "bild_einfuegen": "bild_ein"}.get(name, "klick" if name in _KLICKS else name), None)
        try:
            if getan is not None and not (davor is None and getan in (self._zeichnung, self._fenster, self._oeffne)):
                getan(name, d, davor)
        except Exception as e:
            self.w.protokoll.schreibe("fehler_schritte", grund=repr(e)[:200])

    def _zeichnung(self, name: str, d: dict, davor) -> None:
        jetzt, roh = {f["nr"]: f for _, _, f in self.bild()}, self._roh
        if name == "zeichne":
            self._roh, self._gerade = {**roh, **{str(f["name"]).lower(): f for f in self._gerade if f.get("name")}}, []
        alt = {f["nr"]: f for seit, dauer, f in davor if time.monotonic() - seit < dauer}
        neu, weg = [n for n in jetzt if n not in alt], [n for n in alt if n not in jetzt]
        anders = [n for n in jetzt if n in alt and jetzt[n]["form"] != "tafel" and _inhalt(jetzt[n]) != _inhalt(alt[n])]
        if not (neu or weg or anders):
            return
        namen = [_kurz(str(f.get("name") or f.get("text") or f["form"]), 24) for f in ([jetzt[n] for n in neu if jetzt[n]["form"] != "tafel" or jetzt[n].get("text")] or [jetzt[n] for n in anders] or [alt[n] for n in weg])]
        namen = [f"{', '.join(teile)} in {_kurz(str(f.get('name')), 24)}" for f in d.get("formen") or () if f.get("dazu") and (teile := _teile(f))] or namen
        was = ", ".join(dict.fromkeys(namen)) or "die Tafel"
        self.merke("zeichnung", f"weggewischt: {was}" if weg and not neu else was, lambda: self._zeichnung_zurueck(set(neu), {n for n in (*weg, *anders)}, davor, roh))

    def _nr(self, nr: str) -> str:
        """Die Nummer, unter der diese Zeichnung jetzt dasteht: Was wiederkam, bekam eine neue (_wieder_hin)."""
        while nr in self._neue_nr:
            nr = self._neue_nr[nr]
        return nr

    def _zeichnung_zurueck(self, neu: set, wieder: set, davor, roh: dict) -> str:
        w, self._roh = self.w, roh
        with w._tafel_sperre:
            da = {f["nr"]: f for _, _, f in w.zeichnungen if f.get("nr")}
            weg, kommt = [da[n] for n in map(self._nr, neu) if n in da], [(s, d, f) for s, d, f in davor if f["nr"] in wieder]
            for s, d, f in kommt:  # an seine Stelle, wo jetzt das Neue steht: So wechselt es weich, und die Tafel darunter bleibt ruhig
                dort = da.get(self._nr(f["nr"])) or next((g for g in weg if g["form"] != "tafel" and f["form"] != "tafel" and self._gleich(g, f)), None)
                weg = [g for g in weg if g is not dort]
                self._wieder_hin(f, max(d - (time.monotonic() - s), 60.0), dort)
            if weg:
                w._nimm(weg)
            return "" if weg or kommt else "stand schon nicht mehr da"

    @staticmethod
    def _gleich(a: dict, b: dict) -> bool:
        return bool(a.get("name")) and str(a["name"]).lower() == str(b.get("name") or "").lower() or a["form"] == b["form"] and bool(a.get("text")) and a["text"] == b.get("text")

    def _wieder_hin(self, alt: dict, dauer_s: float, dort: dict | None) -> None:
        """Eine Form, wie sie war, sofort fertig. Unter einer neuen Nummer: Was die Bühne einmal wegnahm, zeichnet sie unter der alten nie wieder."""
        w, nr = self.w, f"f{next(self.w._nummern)}"
        roh = {k: x for k, x in alt.items() if k not in ("bleibt", "lektion", "schirm", "ersetzt")} | {"nr": nr}
        with w._auf(w._abbild_von(alt.get("schirm")) or w._ort):
            g = {**w._fuer_buehne([roh])[0], "nr": nr, **({"ersetzt": dort["nr"]} if dort else {})}
            w.buehne.sende({"art": "zeichne", "formen": [g], "dauer_ms": int(dauer_s * 1000), "bleibt": alt.get("bleibt") is True, "sofort": True, **({"lektion": True} if alt.get("lektion") else {})})
        z = (time.monotonic(), dauer_s, {**alt, "nr": nr})
        i = next((i for i, x in enumerate(w.zeichnungen) if dort is not None and x[2].get("nr") == dort["nr"]), None)
        w.zeichnungen = [*w.zeichnungen, z] if i is None else [*w.zeichnungen[:i], z, *w.zeichnungen[i + 1:]]
        self._neue_nr[alt["nr"]] = nr

    def _wo(self) -> tuple:
        h = self.w.haende
        vorn = h.lage_vorn()
        return vorn.prozess.lower(), getattr(h, "vorn_merken", lambda: None)(), vorn.titel

    def _tippte(self, texte: list[str], mal: int) -> None:
        wo = self._wo()
        self.merke("text", "Text " + _kurz(texte[-1]) if texte else "Text", lambda: self._strg_z(wo, mal, texte), sieht=True)

    def _type(self, name: str, d: dict, davor) -> None:
        if (text := str(d.get("text") or "")).strip():
            self._tippte([text], max(self.w.stuecke, 1))

    def _key(self, name: str, d: dict, davor) -> None:
        taste, wo = str(d.get("text") or "").lower().replace(" ", ""), self._wo()
        if taste == "ctrl+z":
            self._vergiss("text", "tasten")
        elif wo[0] in SCHREIBT and taste in _AENDERT:
            mal = int(min(max(d.get("repeat") or 1, 1), 20))
            if taste in ("return", "enter", "tab", "shift+return") and self.liste and self.liste[-1].art == "text" and self.uhr() - self.liste[-1].wann < 1.5:
                return  # der Umbruch nach dem Text gehört zu ihm
            self.merke("tasten", f"Taste {taste}", lambda: self._strg_z(wo, mal, []), sieht=True)
        elif taste in ("return", "enter", "ctrl+return", "ctrl+enter"):  # in einem Chat ist es damit draussen: Strg+Z im leeren Feld wäre kein Zurück
            self.merke("fest", "Enter", "Was damit abgeschickt oder ausgelöst wurde, lässt sich nicht zurückholen. Sagen Sie es ihm.")

    def _bild_ein(self, name: str, d: dict, davor) -> None:
        if name == "ausschnitt" and d.get("wohin") != "einfuegen":
            return
        wo = self._wo()
        self.merke("tasten", "eingefügtes Bild", lambda: self._strg_z(wo, 1, []), sieht=True)

    def _left_click_drag(self, name: str, d: dict, davor) -> None:
        if (wo := self._wo())[0] in SCHREIBT:
            self.merke("tasten", "mit der Maus gezogen", lambda: self._strg_z(wo, 1, []), sieht=True)

    def _klick(self, name: str, d: dict, davor) -> None:
        typ, ding = getattr(self.w.taten._ziel, "da", ("", "", -1))[0], str(d.get("name") or "")
        if typ not in _KLICKT_NUR_HIN:
            self.merke("fest", f"Klick auf {_kurz(ding)}" if ding else "ein Klick", "Ob ein Klick etwas geändert hat, weiss das Programm nicht. Sehen Sie nach: Hat er es, dann dort selbst zurückstellen (key ctrl+z, der Schalter nochmals), sonst nochmals `austausch` mit zurueck.")

    def _folge(self, name: str, d: dict, davor) -> None:
        texte = [str(s.get("was") or "") for s in d.get("schritte") or () if isinstance(s, dict) and s.get("tu") == "tippe"]
        if texte:
            return self._tippte(texte, len(texte))
        if self._wo()[0] not in SCHREIBT:
            self.merke("fest", "mehrere Handgriffe", "Diese Handgriffe lassen sich nicht sicher zurücknehmen. Sehen Sie nach, und stellen Sie es dort selbst wieder um.")

    def _text_aendern(self, name: str, d: dict, davor) -> None:
        if d.get("zurueck"):
            self._vergiss("aenderung")
        else:
            self.merke("aenderung", "Änderung im Text", lambda: self.w.textaendern.zurueck(), sieht=True)

    def _dateien(self, name: str, d: dict, davor) -> None:
        if d.get("zurueck"):
            self._vergiss("datei")
        elif d.get("ordnen") or d.get("umbenennen") or d.get("weg"):
            self._vergiss("datei", nur=lambda s: s.wann > self.uhr() - GLEICH_S and s is self.liste[-1])  # ein Aufräumen in mehreren Aufrufen geht auch nur zusammen zurück (dateien.py)
            self.merke("datei", "Dateien geordnet" if not d.get("weg") else "Dateien in den Papierkorb gelegt", lambda: str(self.w._w_dateien(zurueck=True)[0]), sieht=False)

    def _merkzettel(self, name: str, d: dict, davor) -> None:
        self.merke("fest", "Merkzettel", "Den Merkzettel stellen Sie mit `merkzettel` selbst wieder her, wie er war.")

    def _einstellung(self, name: str, d: dict, davor) -> None:
        if d.get("was") not in ("", None):
            self.merke("fest", "eine Einstellung", "Eine Einstellung stellen Sie mit `einstellung` selbst wieder um.")

    def _fenster(self, name: str, d: dict, davor) -> None:
        alt, vorn = davor
        danach = {f.hwnd: (_kasten(f), f.klein) for f in self.w.haende.fenster() if hasattr(f, "hwnd")}
        bewegt = [f for f in alt if danach.get(f.hwnd, (_kasten(f), f.klein)) != (_kasten(f), f.klein)]
        self.merke("fenster", f"Fenster {_kurz(str(d.get('titel') or ''))}" if name == "fenster" else "Fenster angeordnet", lambda: self._fenster_zurueck(bewegt, vorn, danach))

    def _oeffne(self, name: str, d: dict, davor) -> None:
        alt, vorn = davor
        h = self.w.haende
        neu, titel, nun = getattr(h, "vorn_merken", lambda: None)(), h.lage_vorn().titel, {f.hwnd: f for f in h.fenster() if hasattr(f, "hwnd")}
        namen, browser = self.w._namen_von(str(d.get("name") or "")), self.w.regeln.browser
        kam = [n for n, f in nun.items() if n not in {a.hwnd for a in alt} and (n == neu or (f.prozess.lower() in browser if name == "webseite" else self.w._passt(f, namen)))]
        self.merke("fenster", _kurz(str(d.get("name") or d.get("url") or "")), lambda: self._geoeffnet_zurueck(alt, vorn, kam, neu, titel, name == "webseite"))

    def _vergiss(self, *arten: str, nur=None) -> None:
        """Claude nahm das Letzte dieser Art auf dem einzelnen Weg zurück."""
        if (s := next((s for s in reversed(self.liste) if s.art in arten and (nur is None or nur(s))), None)) is not None:
            self.liste.remove(s)

    def gleich_zurueck(self, satz: str) -> bool:
        """"Mach das rückgängig" ohne Claude: nur, wenn das Letzte eben erst war und sich sicher zurücknehmen lässt. Alles andere ("Das davor war besser") versteht Claude."""
        from .dateien import _BLOSS
        from .weiche import norm
        s = self.liste[-1] if self.liste else None
        return s is not None and callable(s.zurueck) and s.art != "datei" and self.uhr() - s.wann < GLEICH_S and bool(_BLOSS.match(norm(satz)))

    # -- zurück --------------------------------------------------------------------------------------------------------------
    def nimm(self, mal: int = 1) -> tuple[str, bool]:
        """Die letzten Schritte zurück, der neuste zuerst. (Text für Claude, braucht er ein neues Bild?). Beim Ersten, das nicht geht, ist Schluss."""
        with self._sperre:
            if schon := self.schon:
                self.schon = ""
                return f"OK, das hat das Programm schon getan, weg ist: {schon}.{self._davor()} Machen Sie es gleich anders und bauen Sie weiter.", False
            return self._nimm(mal)

    def gesehene_weg(self, wann: float) -> str:
        """Der Schritt, den er sah, als er zu reden begann, und was seither dazukam: weg, wenn es lauter Zeichnungen sind. Der erste des Auftrags bleibt, solange es mehrere sind: "Das davor war besser" sagt
        niemand, damit die Tafel leer ist. Gibt, was weg ist; "" heisst, das macht Claude."""
        with self._sperre:
            hier = [s for s in self.liste if s.auftrag == self.w.taten.von_claude]
            n = min(1 + sum(s.wann > wann - SIEHT_S for s in hier), max(len(hier) - 1, 1))
            weg = hier[-n:]
            if not weg or n > 4 or any(s.art != "zeichnung" for s in weg):
                return ""
            self._nimm(n)
            self.schon = ", ".join(s.was for s in reversed(weg))
            return self.schon

    def _nimm(self, mal: int) -> tuple[str, bool]:
        from .werkzeuge import FalscheEingabe
        weg, sieht = [], False
        for _ in range(min(max(int(mal), 1), MERKT)):
            if not self.liste:
                break
            s = self.liste[-1]
            bisher = f"Zurückgenommen: {', '.join(weg)}. " if weg else ""
            if not callable(s.zurueck):
                self.liste.pop()  # beim nächsten Mal ist dran, was davor war
                raise FalscheEingabe(f"{bisher}Das Letzte war: {s.was}. {s.zurueck} Zurückgenommen ist {'davon ' if weg else ''}nichts." + self._davor())
            self._nimmt = True
            try:
                wie = s.zurueck()
            except FalscheEingabe as e:
                raise FalscheEingabe(f"{bisher}{s.was} liess sich nicht zurücknehmen: {e}") from None
            finally:
                self._nimmt = False
            self.liste.pop()
            weg.append(s.was + (f" ({wie})" if wie and s.art == "zeichnung" else ""))
            sieht = sieht or s.sieht
        self.w.protokoll.schreibe("schritt_zurueck", schritte=len(weg))
        if not weg:
            raise FalscheEingabe("Es gibt keinen Schritt, den Sie zurücknehmen könnten.")
        return f"OK, zurückgenommen: {', '.join(weg)}.{self._davor()} Machen Sie es gleich anders und bauen Sie weiter.", sieht

    def _davor(self) -> str:
        return f" Davor kam: {self.liste[-1].was}." if self.liste else ""

    def _strg_z(self, wo: tuple, mal: int, texte: list[str]) -> str:
        """Strg+Z im selben Fenster. Gibt Windows den Text her, drückt er so oft, bis das Getippte weg ist, und sieht nach, ob wirklich nur das weg ist: Schrieb der Nutzer inzwischen weiter, nähme Strg+Z zuerst seines.
        Sonst so oft, wie er Stücke eingefügt hat, und Claude sieht im Bild nach."""
        from .textaendern import MEHR, einheitlich
        from .werkzeuge import FalscheEingabe
        w, jetzt = self.w, self._wo()
        if (jetzt[0], jetzt[1]) != (wo[0], wo[1]):
            raise FalscheEingabe(f"Es war in einem anderen Fenster ({_kurz(wo[2], 60)}). Holen Sie es mit `fenster` nach vorn, dann nochmals.")
        glatt = lambda t: " ".join(einheitlich(t).split())  # noqa: E731
        gelesen = lambda: w.textaendern._gelesen() if texte and wo[0] in SCHREIBT else None  # noqa: E731
        seines, vorher = [t for t in map(glatt, texte) if t], gelesen()
        soll = glatt(vorher) if vorher is not None else None
        for t in reversed(seines) if soll is not None else ():
            i = soll.rfind(t)
            soll = soll[:i] + soll[i + len(t):] if i >= 0 else None
            if soll is None:
                break
        if soll is None and self.liste and self.uhr() - self.liste[-1].wann > BLIND_S:
            raise FalscheEingabe("Das ist länger her, und ob seither jemand weitergeschrieben hat, sagt Windows hier nicht: Strg+Z nähme vielleicht das. Sehen Sie nach, und löschen Sie genau diese Stelle.")
        for nr in range(mal + (MEHR if soll is not None else 0)):
            w.halt()
            w._kasten("key", {"text": "ctrl+z"})  # durch den Pförtner wie jede Taste
            w.schlafe(0.05)
            if soll is not None and glatt(gelesen() or "") == glatt(soll):
                break
        else:
            if soll is not None:
                w._kasten("key", {"text": "ctrl+y", "repeat": mal + MEHR})
                w.dokument.vergiss()
                raise FalscheEingabe("Seither wurde dort weitergeschrieben, Strg+Z nähme zuerst das. Es steht alles noch da: Löschen Sie genau diese Stelle mit `text_aendern`.")
        w.dokument.vergiss()
        return ""

    def _fenster_zurueck(self, alt: list, vorn, danach: dict | None = None) -> str:
        """Jedes Fenster, das er bewegt hat, wieder an seinen Platz, und nach vorn, was vorn war. danach: wohin er sie gelegt hatte. Liegt eines inzwischen anderswo, hat es der Nutzer dorthin gezogen, und dort bleibt es."""
        w, h = self.w, self.w.haende
        nun = {f.hwnd: f for f in h.fenster() if hasattr(f, "hwnd")}
        flaechen = [tuple(m["arbeit"]) for m in h.monitore()]
        for f in alt:
            da = nun.get(f.hwnd)
            if da is None or gesperrt(da.prozess, da.titel, w.regeln) or danach is not None and danach.get(f.hwnd) != (_kasten(da), da.klein):
                continue
            w._tor("ordne", {"anordnung": "zurueck"}, lambda da=da: Lage(da.prozess, da.titel), "Zurücklegen")
            w.halt()
            if f.klein:
                h.platziere(da, "minimiert")
            elif _fuellt(_kasten(f), flaechen):
                h.platziere(da, "maximiert")
            elif None not in _kasten(f):
                l, o, r, u = _kasten(f)
                h.setze_rechteck(da, (l, o, r - l, u - o))
            else:
                h.platziere(da, "vorn")
        self._nach_vorn(vorn, nun)
        return ""

    def _geoeffnet_zurueck(self, alt: list, vorn, kam: list, hwnd, titel: str, seite: bool) -> str:
        """Nichts wird beendet: Ein neues Fenster geht in die Taskleiste, der Tab, den er selbst eben öffnete, geht zu, und nach vorn kommt, was vorher da war."""
        w, h = self.w, self.w.haende
        nun = {f.hwnd: f for f in h.fenster() if hasattr(f, "hwnd")}
        davor = {f.hwnd: f for f in alt}
        if seite and not kam and hwnd is not None and getattr(h, "vorn_merken", lambda: None)() == hwnd and (lage := h.lage_vorn()).titel == titel and pruefe("key", {"text": "ctrl+w"}, lage, w.regeln).art == ERLAUBT:
            w._kasten("key", {"text": "ctrl+w"})
        for n in kam if kam else [hwnd] if hwnd in davor and davor[hwnd].klein else []:
            if (f := nun.get(n)) is not None and not gesperrt(f.prozess, f.titel, w.regeln):
                h.platziere(f, "minimiert")
        self._nach_vorn(vorn, nun)
        return ""

    def _nach_vorn(self, hwnd, nun: dict) -> None:
        f = nun.get(hwnd)
        if f is not None and not gesperrt(f.prozess, f.titel, self.w.regeln):
            self.w.haende.vorn_zurueck(hwnd)

    # -- gelesen -------------------------------------------------------------------------------------------------------------
    def letzter(self) -> Schritt | None:
        """Der letzte Schritt des laufenden Auftrags, wenn er noch frisch ist: Den meint, wer hineinredet."""
        s = self.liste[-1] if self.liste else None
        return s if s is not None and s.auftrag == self.w.taten.von_claude and self.uhr() - s.wann < GLEICH_S else None

    def baut(self) -> bool:
        """Entsteht gerade etwas: eine Zeichnung, ein Text, eine Folie? Dann ändert "Nein, ..." nur das Letzte, statt alles anzuhalten."""
        return (s := self.letzter()) is not None and s.art in ("zeichnung", "text", "aenderung", "tasten")

    def seit(self, wann: float | None) -> str:
        """Was zu sehen war, als sein Satz begann, und was seither dazukam: Bis ein Satz erkannt ist, stehen bei schnellen Schritten schon zwei weitere da."""
        jetzt, da = self.uhr(), [s for s in self.liste if s.auftrag == self.w.taten.von_claude]
        if not da:
            return ""
        davor = [s for s in da if s.wann <= (jetzt if wann is None else wann) - SIEHT_S]
        danach = [s for s in da if s not in davor]
        teile = [f"Als er zu reden begann, war Ihr letzter Schritt: {davor[-1].was}." if davor else "Als er zu reden begann, war von diesem Auftrag noch nichts zu sehen."]
        if danach:
            teile.append(f"Seither kam dazu: {', '.join(s.was for s in danach)}.")
        return " ".join(teile)


def _teile(f: dict) -> list[str]:
    """Wie heisst, was hier neu dazukommt? «DNS» sagt mehr als der Name des ganzen Netzes."""
    neu = [str(x.get("text") or x.get("name") or x.get("id") or "") if isinstance(x, dict) else " ".join(map(str, x)) if isinstance(x, list) else str(x) for k in LISTEN for x in f.get(k) or ()]
    return [_kurz(t, 24) for t in neu if t.strip()][:2]


def _inhalt(f: dict) -> dict:
    """Ohne Platz und Dauer: Rückt etwas zur Seite, weil daneben Neues kommt, ist es noch dasselbe."""
    return {k: v for k, v in f.items() if k not in ("x", "y", "x2", "y2", "mass", "gross", "groesse", "bleibt", "schirm", "lektion", "ersetzt", "steht")}


def _kasten(f) -> tuple:
    return tuple(getattr(f, n, None) for n in ("links", "oben", "rechts", "unten"))


def _fuellt(kasten: tuple, flaechen: list[tuple]) -> bool:
    return None not in kasten and any(max(abs(a - b) for a, b in zip(kasten, m)) <= 8 for m in flaechen)


@dataclass(frozen=True)
class Ruf:
    satz: str
    wann: float  # wann er zu reden begann
    klar: bool  # klar zum letzten Schritt: Der nächste beginnt gar nicht erst
    name: bool = False  # mit seinem Namen oder der Taste gesagt
    taste: bool = False  # und er zählt wie einer mit Taste (Dirigent.wie_taste)
    weg: str = ""  # was das Programm darauf schon zurückgenommen hat


def _blank(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


class Austausch:
    """Bauen sie gerade zusammen, und was rief er dabei hinein? d (das Hauptprogramm) kommt mit anschliessen(); ohne bleibt nur die Liste der Schritte."""

    def __init__(self, w, uhr=time.monotonic):
        self.w, self.uhr, self.d = w, uhr, None
        self.schritte = Schritte(w, uhr)
        self.gesagt = False  # sagte er, dass sie es zusammen machen?
        self.erklaert: bool | None = None  # will er zu jedem Schritt einen Satz? None: wie eingestellt
        self.offen: list[Ruf] = []  # Claude weiss es noch nicht
        self.ohne_namen = False  # kam der laufende Auftrag nur, weil er nach dem letzten noch zuhörte?
        self._nachher, self._ende, self._wieder_ab, self._gelesen_um = False, -1e9, -1e9, -1e9

    def anschliessen(self, d) -> None:
        self.d = d

    # -- läuft es? -------------------------------------------------------------------------------------------------------------
    def an(self) -> bool:
        """Zählt gerade auch, was er ohne Namen hineinruft?"""
        return self.gesagt or self.d is not None and self.d.immer()

    def _arbeitet(self) -> bool:
        """Nur im gewöhnlichen Auftrag: nie, während ein Chat spricht, ein Ablauf gelernt, besprochen oder mit einem Ja für alles ausgeführt wird, und nicht mit dem lokalen Modell. Eine Erklärung
        und ein Gespräch haben ihre eigene Art, ihn ausreden zu lassen."""
        d, w = self.d, self.w
        return d is not None and d.beschaeftigt() and not d.stopp.is_set() and d.weg != "lokal" and not (w.plan is not None or w.darf_ablauf or w.erlaubnis is not None or w.erklaert or w.gespraech.an or getattr(d.chat, "vom_chat", False) or d.chat.karten())

    def stelle(self, zusammen: bool) -> None:
        if zusammen and not self.an() and self.d is not None:
            self.d.buehne.sende({"art": "sage", "text": T("austausch.an")})  # man sieht, dass er jetzt auch ohne Namen hört
        self.gesagt = zusammen
        self._horche()
        self.offen = [r for r in self.offen if zusammen or r.name]

    def neuer_auftrag(self) -> None:
        """Es bleibt beim Zusammen, solange er gleich weitermacht."""
        d = self.d
        self.ohne_namen = self.nachher and d is not None and not (getattr(d, "_mit_weckwort", False) or getattr(d, "_auftrag_mit_taste", False))
        self.gesagt, self._nachher, self.offen = self.baut_weiter(), False, []
        self.erklaert = self.erklaert if self.uhr() - self._ende < BLEIBT_S else None
        self._horche()

    def _horche(self) -> None:
        """Ob am PC etwas redet, weiss er nur, wenn er die ganze Zeit darauf achtet. Bei "Karten: Nur bei Wichtigem" tut er das ohnehin, sonst nur, solange sie zusammen bauen."""
        d = self.d
        if d is None or not hasattr(d, "ja_ohne_taste_stellen"):
            return
        try:
            if (getattr(getattr(d.freigabe, "horcher", None), "_dauernd", None) is not None) is not (self.an() or d.nur_wichtiges()) and not getattr(d.freigabe, "offen", False):
                d.ja_ohne_taste_stellen()
        except Exception as e:  # nie einen Auftrag aufhalten: Dann zählt eben kein Satz ohne Namen
            d.protokoll.schreibe("fehler_schritte", grund=repr(e)[:200])

    def baut_weiter(self) -> bool:
        return self.gesagt and self.uhr() - self._ende < BLEIBT_S

    @property
    def nachher(self) -> bool:
        """Hört er nur noch zu, weil sie eben zusammen gebaut haben? Dann hat ein Satz ohne Namen keine Rechte (Dirigent.wie_taste)."""
        return self._nachher and self.uhr() - self._ende < BLEIBT_S

    def zu_ende(self, gestoppt: bool, hoert_zu: bool = False) -> str:
        """Der Auftrag ist vorbei. Gibt, was er zuletzt klar zum letzten Schritt sagte und Claude nicht mehr hörte: Das ist der nächste."""
        self._ende, rest, self.offen = self.uhr(), next((r.satz for r in reversed(self.offen) if r.klar), ""), []
        if gestoppt:
            self.gestoppt()
        if self.ohne_namen and self.schritte.letzter() is None:  # der Satz galt nicht ihm: Sonst hörte er nach jedem Gespräch im Zimmer weiter mit
            self.gesagt = False
        self._nachher = not (gestoppt or rest or hoert_zu) and self.gesagt
        return "" if gestoppt else rest

    def gestoppt(self) -> None:
        """"Stopp" heisst auch: nicht mehr mithören."""
        self.gesagt, self._nachher, self.offen, self.erklaert, self._gelesen_um = False, False, [], None, -1e9

    def text(self) -> str:
        """Für Claude mit jedem Auftrag; leer, wenn sie nicht zusammen bauen und er keine Sätze dazu will."""
        return " ".join(x for x in (self._text_zusammen(), ERKLAERT if self.will_saetze() else "") if x)

    def _text_zusammen(self) -> str:
        if not self.an():
            return ""
        return ("Er hört Ihnen zu und redet vielleicht hinein, auch ohne Ihren Namen. Bauen Sie etwas auf, dann wie bei `austausch` beschrieben: kleine Schritte hintereinander in einer Antwort, ohne auf ein Ja zu warten."
                + (" Dieser Auftrag kam ohne Ihren Namen, vielleicht galt er jemand anderem: Passt er nicht zu dem, was Sie eben zusammen gebaut haben, antworten Sie nur mit OK." if self.ohne_namen else ""))

    # -- zu jedem Schritt ein Satz -------------------------------------------------------------------------------------------------------
    def will_saetze(self) -> bool:
        from . import konfig
        return self.erklaert if self.erklaert is not None else konfig.versuch_auf_wunsch(getattr(self.d, "k", None), "erklaeren")

    def sage(self, satz: str) -> None:
        """Was jetzt kommt und warum: Der Satz davor ist zuerst zu Ende gesprochen, stumm zu Ende gelesen. Danach geht es sofort weiter, der Schritt erscheint also, während man es hört. Redet er
        hinein, sagt er nichts mehr: Der nächste Schritt beginnt dann ohnehin nicht (haelt)."""
        w, satz = self.w, " ".join(satz.split())
        with w._fremd():
            w._warte(lambda: self.wartet() or not self._klingt_noch(), SATZ_S)
        if self.wartet():
            return
        from .sprachwahl import wie_im_text
        from .werkzeuge import LESEN_S
        w.buehne.sende({"art": "sage", "text": satz})
        with wie_im_text(satz), w.als("antwort"):  # er will es hören, auch neben Musik (mund.py)
            w.mund.sage(satz)
        laut = getattr(w.mund, "spricht", None) is not None and getattr(w.mund, "an", True) and not getattr(w.mund, "stumm", False)
        self._gelesen_um = self.uhr() + (LUFT_S if laut else max(1.4, len(satz) * LESEN_S))

    def _klingt_noch(self) -> bool:
        if (spricht := getattr(self.w.mund, "spricht", None)) is not None and spricht.is_set():
            self._gelesen_um = max(self._gelesen_um, self.uhr() + LUFT_S)
        return self.uhr() < self._gelesen_um

    # -- er redet hinein -------------------------------------------------------------------------------------------------------------
    def hoert(self, text: str, eigen: bool) -> bool:
        """Vom Hauptprogramm, für einen Satz ohne Namen und ohne Taste, während er arbeitet. True: Er zählt als Zwischenruf. False: Es bleibt, wie es war."""
        d = self.d
        if d is None or not self.an() or not self._arbeitet() or d.freigabe.offen:
            return False
        if self.gilt_nicht(text, eigen):
            return False
        self._ruf(Ruf(" ".join(text.split()), d.begann(), self._klar(text)))
        return True

    def hoert_namen(self, text: str, anders: bool, mit_taste: bool) -> bool:
        """Derselbe Zuruf mit Namen oder Taste ("Nein, grösser"), während er etwas aufbaut: Er ändert das Letzte und macht weiter, statt von vorn zu beginnen. False: ein Satz wie bisher."""
        if not self._arbeitet() or not self.schritte.baut() or not (anders or self._klar(text)):
            return False
        self.d.protokoll.schreibe("zwischenruf", gilt=True, name=True, laenge=len(text), art=self.schritte.letzter().art)
        self._ruf(Ruf(" ".join(text.split()), self.d.begann(), True, True, mit_taste))
        return True

    def meint_das_letzte(self, b, text: str, name: bool, eigen: bool, mit_taste: bool) -> bool:
        """"Mach das weg" und "Mach das grösser" sind feste Befehle für die ganze Tafel. Während er etwas aufbaut, ist damit der letzte Schritt gemeint: Sonst wäre mit einem Satz alles weg, was sie zusammen gebaut haben.
        True: Es ist ein Zwischenruf geworden."""
        if not (b.art == "wischen" and _DAS_LETZTE.search(text) or b.art == "tafel" and b.teile[0] in ("das", "es") and b.teile[1:] in (("groesser",), ("kleiner",))) or _ALLES.search(text):
            return False
        return self.hoert_namen(text, True, mit_taste) if name else self.an() and self.schritte.letzter() is not None and self.hoert(text, eigen)

    def _ruf(self, r: Ruf) -> None:
        if r.klar and WEG.search(_blank(r.satz)):
            try:
                r = replace(r, weg=self.schritte.gesehene_weg(r.wann))
            except Exception as e:  # dann nimmt es Claude zurück
                self.d.protokoll.schreibe("fehler_schritte", grund=repr(e)[:200])
        self.offen = [*self.offen, r][-3:]
        self.d.werkzeuge.dazwischen.clear()
        rufwache.zeige(self.d, T("blase.zuruf", satz=r.satz[:80]))

    def _klar(self, text: str) -> bool:
        return bool(HALT.search(_blank(text))) and self.schritte.letzter() is not None

    def gilt_nicht(self, text: str, eigen: bool) -> bool:
        """Ein Satz ohne Namen: Kam er sicher nicht vom PC oder von ihm selbst, und klingt er nach einem Zuruf?"""
        grund = self._gilt_nicht(text, eigen)
        self.d.protokoll.schreibe("zwischenruf", gilt=not grund, **({"grund": grund} if grund else {"laenge": len(text)}))
        return bool(grund)

    def _gilt_nicht(self, text: str, eigen: bool) -> str:
        from .weiche import halluzination
        d, worte = self.d, text.split()
        if not worte or len(worte) > LANG_WORTE:
            return "zu lang"
        if halluzination(text):
            return "Erkennung erfunden"
        h, von = getattr(d.freigabe, "horcher", None), getattr(d.ohr, "begonnen", {}).get(getattr(d, "_satz_nr", None))
        if von is None or h is None:
            return "unbekannt, wer spricht"
        if d._koennte_ich_sein(text, von, eigen):
            return "eigene Stimme"
        return "" if h.im_zimmer(von)[0] == "still" else "am PC ist etwas zu hören"  # auch Musik: In Liedern kommt "nein, nicht so" vor

    def wartet(self) -> bool:
        """Sagte er etwas klar zum letzten Schritt, das Claude noch nicht weiss? Dann beginnt kein weiterer (werkzeuge._runde_bloecke, folge.py)."""
        return any(r.klar for r in self.offen)

    def haelt(self, name: str) -> bool:
        """Vor dem nächsten Schritt: ausreden lassen, und beginnt er nun nicht mehr? Was Claude gerade zeichnet und schon zu sehen ist, kommt noch ganz."""
        self.lass_ausreden()
        return self.wartet() and name != "austausch" and not (self.w.mit is not None and self.w.mit.steht_schon(name))

    def nimm(self) -> list[Ruf]:
        offen, self.offen = self.offen, []
        return offen

    def zeilen(self, rufe: list[Ruf]) -> list[str]:
        """Für Claude, mit dem nächsten Ergebnis eines Werkzeugs (alltag.zurufe). Ohne Namen gesagt: Claude entscheidet, ob es ihm gilt."""
        aendern = ("ändern Sie genau diesen Schritt (`austausch` mit zurueck, oder dieselbe Stelle nochmals anders) und bauen gleich weiter, ohne neu anzufangen und ohne zu fragen.")
        return [f"Der Nutzer redet hinein: «{r.satz}». Das Programm hat darauf schon zurückgenommen: {r.weg}. Tun Sie das nicht nochmals; bauen Sie gleich weiter, ohne es oder anders." if r.weg else
                f"Der Nutzer redet hinein: «{r.satz}». {self.schritte.seit(r.wann)} " + (f"Meint er Ihre Arbeit, {aendern}" if r.name else
                f"Ihren Namen sagte er nicht. Passt es zu Ihrer Arbeit, {aendern} Passt es nicht, war es nicht für Sie: Bauen Sie weiter wie geplant, ohne ein Wort darüber. Etwas Neues beginnen, öffnen, senden oder löschen Sie deswegen nie.")
                for r in rufe]

    # -- ausreden lassen ------------------------------------------------------------------------------------------------------------
    def _redet(self) -> bool:
        """Redet er gerade, und könnte es dem gelten, was er baut? Fiel sein Name oder hält er die Taste, sicher; sonst nur, wenn sie zusammen bauen."""
        d = self.d
        ohr, ruft = getattr(d, "ohr", None), getattr(d, "redet_er", None)
        if self.schritte.baut() and ruft is not None and ruft():
            return True
        return self.an() and ohr is not None and ohr.redet() and not d.mund.spricht.is_set()

    def lass_ausreden(self) -> None:
        """Vor dem nächsten Schritt: Redet gerade jemand, wartet er kurz, bis der Satz da ist. Galt es nicht ihm, wartet er eine Weile nicht nochmals: Er baut weiter, auch wenn im Zimmer geredet wird."""
        if self.d is None or self.uhr() < self._wieder_ab or self.offen or not self._arbeitet() or not self._redet():
            return
        with self.w._fremd():
            self.w._warte(lambda: not self._redet(), AUSREDEN_S)
        if not self.offen:
            self._wieder_ab = self.uhr() + WIEDER_S
