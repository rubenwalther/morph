"""Einen offenen Text gezielt ändern (Werkzeug `text_aendern`): Zeilen löschen, Stellen ersetzen, der Rest bleibt Zeichen für Zeichen, wie er war.

Vorher hatte Claude dafür nur Maus und Tastatur. Bei wenigen Zeilen klickte er sie einzeln an, bei vielen markierte er alles und tippte die ganze Datei neu (am
23.12.2026 mit dem echten Claude an 112 Zeilen nachgestellt). Das dauert, und ein Tippfehler reicht. Jetzt nennt er nur, was weg soll oder anders heissen muss. Gerechnet wird hier.

Zwei Wege:
- "ganz", für reinen Text (Editor, Notepad++, VS Code): Der Text kommt über die Zwischenablage, wie er wirklich im Programm steht, wird hier geändert und am Stück zurückgelegt. Ein einziges
  Strg+Z nimmt alles zurück. Was der Nutzer in der Zwischenablage hatte, kommt danach wieder hin.
- "einzeln", für Texte mit Formatierung (Word, WordPad): Windows markiert jede Stelle (uia_text.waehle), von hinten nach vorn. Gelöscht wird nur, wenn genau das markiert ist, was weg soll.
  NOCH NIE UNTER WINDOWS GELAUFEN.

Findet er eine Stelle nicht oder mehrmals, ändert er gar nichts. Danach liest er nach, ob wirklich nur das anders ist. Gespeichert wird nie von selbst. In Chats, Mails und im Browser geht es
nicht: Dort gelten Tippen und die Karte wie bisher.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass

from .dokument import CODE, _UNGESPEICHERT
from .pfoertner import KNOPF_TYPEN, glatt, titel_kern
from .uia_text import SICHT

REIN = CODE | {"notepad.exe", "notepad++.exe", "obsidian.exe", "sublime_text.exe", "pycharm64.exe", "idea64.exe", "webstorm64.exe", "zed.exe"}
MIT_FORM = frozenset({"winword.exe", "wordpad.exe", "soffice.bin", "onenote.exe"})
KOPIERT_S = 1.5  # so lange wartet er nach Strg+C auf das Programm
MEHR = 3  # so oft drückt er höchstens Strg+Z mehr, als er Schritte gemacht hat: Manche Programme zählen Markieren und Einfügen einzeln
VERDECKT = re.compile(r"\[(?:Nummer|Schlüssel) verdeckt\]|\[verdecktes Feld\]")


class Passt(ValueError):
    """Ein Satz für Claude, warum nichts geändert wurde."""


@dataclass(frozen=True)
class Stelle:
    ab: int
    bis: int
    neu: str
    zeile: bool = False  # eine ganze Zeile, die weg soll


# -- rechnen ------------------------------------------------------------------------------------------------------------------------------
def einheitlich(text: str) -> str:
    """Umbrüche als \\n, ohne die Marke für das Ende des Sichtbaren. Sonst nichts: Danach muss der Rest wieder genau so dastehen."""
    return text.replace("\r\n", "\n").replace("\r", "\n").replace(SICHT, "")


def _zeigt(text: str) -> str:
    """Wie `dokument` eine Zeile zeigt: Dort sieht Claude weder Leerzeichen am Ende noch geschützte und unsichtbare Zeichen."""
    return re.sub(r"[\u200b-\u200f\u2060\ufeff\u00ad]", "", text.replace("\u00a0", " ")).rstrip()


def _zeilen(text: str) -> list[tuple[int, int]]:
    """Anfang und Ende jeder Zeile, ohne ihren Umbruch."""
    aus, ab = [], 0
    for z in text.split("\n"):
        aus.append((ab, ab + len(z)))
        ab += len(z) + 1
    return aus


def _kurz(text: str) -> str:
    t = " ".join(text.split())
    return f"«{t[:60]}{'…' if len(t) > 60 else ''}»"


def _weg(text: str, was: str) -> list[Stelle]:
    """Jede Stelle, an der diese Zeile (oder diese Zeilen hintereinander) steht."""
    zeilen, soll = _zeilen(text), [_zeigt(z) for z in einheitlich(was).split("\n")]
    if len(soll) > 1 and not soll[-1]:  # "asdf\n" meint die Zeile, nicht auch die leere danach
        soll.pop()
    da = [_zeigt(text[a:b]) for a, b in zeilen]
    eng = lambda liste: [" ".join(z.split()) for z in liste]  # noqa: E731
    for ist, muss in ((da, soll), (eng(da), eng(soll))):  # zuerst genau, dann ohne auf Einrückung und Abstände zu achten
        aus, i = [], 0
        while i <= len(ist) - len(muss):
            if ist[i:i + len(muss)] != muss:
                i += 1
                continue
            ab, bis = zeilen[i][0], zeilen[i + len(muss) - 1][1]
            if bis < len(text):
                bis += 1  # samt Umbruch
            elif ab:
                ab -= 1  # die letzte Zeile: der Umbruch davor, sonst bliebe eine leere stehen
            aus.append(Stelle(ab, bis, "", True))
            i += len(muss)
        if aus:
            return aus
    return []


def _ersetzt(text: str, alt: str, neu: str, alle: bool) -> list[Stelle]:
    alt, neu = einheitlich(alt), einheitlich(neu)
    if not alt.strip():
        raise Passt("alt ist leer. Nennen Sie das Stück Text, das dort steht.")
    funde = [(m.start(), m.end()) for m in re.finditer(re.escape(alt), text)]
    if not funde:  # `dokument` zeigt Leerzeichen am Zeilenende und mehrere leere Zeilen nicht: Die Abstände dürfen anders sein, die Wörter nicht
        teile = [r"\s*\n\s*" if "\n" in t else r"[^\S\n]+" if t.isspace() else re.escape(t) for t in re.split(r"(\s+)", alt.strip()) if t]
        funde = [(m.start(), m.end()) for m in re.finditer("".join(teile), text)]
        neu = neu.strip("\n") if alt != alt.strip() else neu
    if not funde:
        raise Passt(f"{_kurz(alt)} steht so nicht im Text.")
    if len(funde) > 1 and not alle:
        raise Passt(f"{_kurz(alt)} kommt {len(funde)}-mal vor. Nehmen Sie etwas Text davor oder danach dazu, oder alle: true.")
    return [Stelle(a, b, neu) for a, b in funde]


def plane(text: str, zeilen_weg: list[str], ersetzen: list[dict]) -> list[Stelle]:
    """Alle Stellen der Reihe nach. text: mit \\n. Wirft Passt, wenn auch nur eine nicht sicher ist: Dann ändert er gar nichts."""
    if VERDECKT.search("\n".join([*zeilen_weg, *(e["alt"] for e in ersetzen)])):
        raise Passt("Darin steht etwas, das das Programm vor Ihnen verdeckt (eine Nummer oder ein Schlüssel). Nehmen Sie nur den Text daneben.")
    fehlt, stellen = [], []
    for z in dict.fromkeys(zeilen_weg):
        funde = _weg(text, z)
        stellen += funde
        fehlt += [] if funde else [z]
    if fehlt:
        raise Passt("Diese Zeilen stehen so nicht im Text: " + ", ".join(_kurz(z) for z in fehlt[:8]) + ". Lesen Sie ihn mit `dokument` nochmals und schreiben Sie sie genau ab, jede ganz.")
    for e in ersetzen:
        stellen += _ersetzt(text, e["alt"], e["neu"], e.get("alle") is True)
    stellen = sorted(set(stellen), key=lambda s: (s.ab, s.bis))
    for a, b in zip(stellen, stellen[1:]):
        if b.ab < a.bis:
            raise Passt(f"Zwei der Änderungen überschneiden sich bei {_kurz(text[b.ab:b.bis])}. Fassen Sie sie zu einer zusammen.")
    if not stellen:
        raise Passt("Es fehlt, was sich ändern soll: zeilen_weg oder ersetzen.")
    return stellen


def fuehre_aus(text: str, stellen: list[Stelle]) -> str:
    for s in reversed(stellen):
        text = text[:s.ab] + s.neu + text[s.bis:]
    return text


def _bericht(stellen: list[Stelle]) -> str:
    weg, neu = sum(s.zeile for s in stellen), sum(not s.zeile for s in stellen)
    return " und ".join(t for t in (f"{weg} {'Zeile' if weg == 1 else 'Zeilen'} gelöscht" if weg else "", f"{neu} {'Stelle' if neu == 1 else 'Stellen'} ersetzt" if neu else "") if t)


# -- tun -----------------------------------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Letzte:
    wo: tuple
    vorher: str
    nachher: str
    wie: str
    schritte: int
    stellen: tuple


class Textaendern:
    """w: werkzeuge.Werkzeuge."""

    def __init__(self, w):
        self.w = w
        self._letzte: Letzte | None = None

    def aendere(self, zeilen_weg: list[str], ersetzen: list[dict]) -> str:
        lage, wo = self._ziel()
        neues = "\n".join(e["neu"] for e in ersetzen)
        self._beginne(neues, neues or "\n".join(zeilen_weg))
        text = self._kopiert(lage) if lage.prozess.lower() in REIN else None
        if text is not None:
            return self._ganz(lage, wo, text, zeilen_weg, ersetzen)
        return self._einzeln(lage, wo, zeilen_weg, ersetzen)

    def _beginne(self, neues: str, karte: str) -> None:
        """Wie vor jedem Tippen: der Pförtner, und ab jetzt hält eine Mausbewegung des Nutzers an."""
        w, h = self.w, self.w.haende
        h.bereit()
        w._tor("type", {"text": neues, "getippt_in": (), "am_stueck": True}, h.lage_fokus, "Tippen", karte)
        w._maus_merken()
        w.halt()
        w.dokument.vergiss()

    def _ziel(self) -> tuple:
        from .werkzeuge import FalscheEingabe
        h = self.w.haende
        vorn, lage = h.lage_vorn(), h.lage_fokus()
        p = vorn.prozess.lower()
        if p not in REIN | MIT_FORM:
            raise FalscheEingabe("`text_aendern` geht im Editor, in Word und in Programmen für Code, und nur im vorderen Fenster. Hier ändern Sie den Text mit Maus und Tasten, Stelle für Stelle.")
        if lage.prozess.lower() != p or lage.passwort or lage.typ in KNOPF_TYPEN or "terminal" in glatt(lage.element):  # im Terminal von VS Code hiesse Strg+C abbrechen
            raise FalscheEingabe("Der Cursor steht nicht im Text. Klicken Sie zuerst hinein, dann nochmals.")
        titel = titel_kern(_UNGESPEICHERT.sub("", vorn.titel))
        fenster = getattr(h, "vorn_merken", lambda: None)()
        return lage, (p, re.split(r" [-\u2013] ", titel)[0] if p in MIT_FORM else titel, fenster)  # Word schreibt zwischendurch "Wird gespeichert" dazu

    @staticmethod
    def _umbenannt(wo: tuple, davor: tuple) -> bool:
        """Dasselbe Fenster, das jetzt anders heisst: Eine nie gespeicherte Notiz heisst im Editor wie ihre erste Zeile, und die hat er vielleicht eben geändert. Oder ein anderer Reiter darin."""
        return bool(wo[2]) and (wo[0], wo[2]) == (davor[0], davor[2]) and wo[1] != davor[1]

    def _noch_dort(self, wo: tuple, auch_umbenannt: bool = False) -> None:
        from .werkzeuge import FalscheEingabe
        self.w.halt()
        jetzt = self._ziel()[1]
        if jetzt != wo and not (auch_umbenannt and self._umbenannt(jetzt, wo)):
            raise FalscheEingabe("Inzwischen liegt ein anderes Fenster vorn, abgebrochen. Neu ansehen.")

    # -- reiner Text: alles auf einmal ----------------------------------------------------------------------------------------------------------
    def _kopiert(self, lage) -> str | None:
        """Der ganze Text, wie er im Programm steht, mit seinen eigenen Umbrüchen; danach ist er markiert. None: Dieser Weg geht hier nicht (ein Bild in der Zwischenablage, das sonst
        verloren wäre, oder ein Editor, der gerade Formatierung zeigt)."""
        w, h = self.w, self.w.haende
        if not (hasattr(h, "ablage_lesen") and hasattr(h, "ablage_nummer")):
            return None
        try:
            if w._ablage_merken()[0] not in ("text", "leer", "reich"):
                return None
            vorher = h.ablage_nummer()
        except OSError:
            return None
        with w._ablage_sperre:  # was jetzt gleich hineinkommt, hat nicht der Nutzer kopiert: Das Zurücklegen vom letzten Mal wartet auf das neue
            w._ablage_nummer = None
        h.taste("ctrl+a", 1)
        h.taste("ctrl+c", 1)
        kasten: list = []

        def da() -> bool:
            try:
                if h.ablage_nummer() == vorher:
                    return False
                kasten.append(h.ablage_lesen())
                return True
            except OSError:  # das Programm schreibt noch
                return False
        try:
            gelesen = w._warte(da, KOPIERT_S, takt=0.03)
        except BaseException:  # "Stopp" oder die Maus: Alles markiert stehen lassen darf er auch dann nicht
            h.taste("ctrl+Home", 1)
            for _ in range(10):  # der Text kommt vielleicht erst noch in die Zwischenablage; käme er nach dem Merken, gälte er als vom Nutzer kopiert
                if h.ablage_nummer() != vorher:
                    break
                time.sleep(0.03)
            raise
        finally:
            w._ablage_zurueck_spaeter(h.ablage_nummer())
        art, inhalt = kasten[0] if gelesen else ("", None)
        if art == "text":
            return inhalt
        if art == "reich" and lage.prozess.lower() != "notepad.exe":  # VS Code legt seine Farben als HTML daneben, das ist trotzdem reiner Text. Der Editor von Windows tut das nur, wenn er Formatierung zeigt
            return inhalt["text"]
        h.taste("ctrl+Home", 1)  # nie alles markiert stehen lassen: Der nächste Buchstabe ersetzte die ganze Datei
        return None

    def _ganz(self, lage, wo: tuple, roh: str, zeilen_weg: list[str], ersetzen: list[dict]) -> str:
        from .werkzeuge import FalscheEingabe
        w, h = self.w, self.w.haende
        try:
            text = einheitlich(roh)
            stellen = plane(text, zeilen_weg, ersetzen)
            soll = fuehre_aus(text, stellen)
            self._noch_dort(wo)
            nummer = h.ablage_setzen(soll.replace("\n", "\r\n") if "\r\n" in roh or "\n" not in roh else soll) if soll else None
        except Passt as e:
            h.taste("ctrl+Home", 1)
            raise FalscheEingabe(f"{e} Geändert ist nichts.") from None
        except OSError:
            h.taste("ctrl+Home", 1)
            raise FalscheEingabe("Die Zwischenablage ist gerade besetzt, geändert ist nichts. Gleich nochmals.") from None
        except BaseException:
            h.taste("ctrl+Home", 1)
            raise
        h.taste("ctrl+v" if soll else "Delete", 1)
        w.schlafe(w.einfuegen_pause_s)
        if nummer is not None:
            w._ablage_zurueck_spaeter(nummer)
        nach = self._kopiert(lage)
        h.taste("ctrl+Home", 1)
        self._letzte = Letzte(wo, text, soll, "ganz", 1, tuple(stellen))
        w.protokoll.schreibe("text_geaendert", wie="ganz", stellen=len(stellen), stimmt=nach is not None and einheitlich(nach) == soll, prozess=lage.prozess)
        return self._antwort(stellen, None if nach is None else einheitlich(nach) == soll)

    # -- mit Formatierung: eine Stelle nach der anderen ----------------------------------------------------------------------------------------------
    def _gelesen(self) -> str | None:
        lies = getattr(self.w.haende, "fenster_text", None)
        roh = self.w.dokument._neben("fenster", lies, 8.0) if lies is not None else None
        return einheitlich(roh.text) if roh is not None and roh.wie == "muster" and roh.text.strip() else None

    def _einzeln(self, lage, wo: tuple, zeilen_weg: list[str], ersetzen: list[dict]) -> str:
        from .werkzeuge import FalscheEingabe
        w, h = self.w, self.w.haende
        waehle, text = getattr(h, "text_waehlen", None), self._gelesen()
        if waehle is None or text is None:
            raise FalscheEingabe("Hier gibt Windows den Text nicht genau genug her, geändert ist nichts. Markieren Sie jede Stelle selbst (dreimal klicken für einen Absatz) und löschen Sie sie, nie alles neu tippen.")
        try:
            stellen = plane(text, zeilen_weg, ersetzen)
        except Passt as e:
            raise FalscheEingabe(f"{e} Geändert ist nichts.") from None
        getan, schritte = [], 0
        for s in reversed(stellen):  # von hinten: So stimmen die Nummern der Stellen davor weiter
            self._noch_dort(wo)
            alt = text[s.ab:s.bis]
            erste = next((z for z in alt.split("\n") if z.strip()), "")
            ab = s.ab + alt.find(erste)
            markiert = w.dokument._neben("markieren", lambda: waehle(alt, erste, text.count(erste, 0, ab)), 4.0) if erste else None
            if markiert is None or einheitlich(markiert) != alt:  # Windows nennt etwas anderes: nichts anfassen
                h.taste("Left", 1)
                self._letzte = Letzte(wo, text, "", "einzeln", schritte, tuple(getan)) if getan else self._letzte
                raise FalscheEingabe(f"{_kurz(alt)} liess sich nicht sicher markieren. " + (f"Geändert ist nur, was dahinter steht: {_bericht(getan)}. Neu ansehen." if getan else "Geändert ist nichts.")
                                     + " Diese Stelle mit Maus und Tasten ändern, nie alles neu tippen.")
            if s.neu:
                w._schreibe(s.neu, lage, lambda: (w.halt(), h.lage_fokus())[1])
            else:
                h.taste("Delete", 1)
            getan.append(s)
            schritte += 1
        soll, nach = fuehre_aus(text, stellen), self._gelesen()
        self._letzte = Letzte(wo, text, soll, "einzeln", schritte, tuple(stellen))
        w.protokoll.schreibe("text_geaendert", wie="einzeln", stellen=len(stellen), stimmt=nach is not None and nach.rstrip() == soll.rstrip(), prozess=lage.prozess)
        return self._antwort(stellen, None if nach is None else nach.rstrip() == soll.rstrip())

    @staticmethod
    def _antwort(stellen: list[Stelle], stimmt: bool | None) -> str:
        rest = {True: "Nachgelesen: Der Rest ist Zeichen für Zeichen, wie er war.", False: "Nachgelesen: Der Text ist nicht genau so, wie er sein sollte. Mit `dokument` ansehen, was anders ist.",
                None: "Nachlesen ging nicht, bitte im Bild prüfen."}[stimmt]
        return f"OK: {_bericht(stellen)}. {rest} Nicht gespeichert. Zurück geht es mit `text_aendern` und zurueck: true."

    # -- zurück ---------------------------------------------------------------------------------------------------------------------------------
    def zurueck(self) -> str:
        """Nimmt die letzte Änderung zurück: Strg+Z, bis wieder genau der alte Text dasteht."""
        from .werkzeuge import FalscheEingabe
        w, h, da = self.w, self.w.haende, self._letzte
        if da is None:
            raise FalscheEingabe("Es gibt keine Änderung mit `text_aendern`, die sich zurücknehmen liesse. Sonst: key ctrl+z.")
        lage, wo = self._ziel()
        umbenannt = self._umbenannt(wo, da.wo)
        if wo != da.wo and not umbenannt:
            raise FalscheEingabe(f"Die Änderung war in einem anderen Fenster («{da.wo[1][:60]}»). Holen Sie es zuerst mit `fenster` nach vorn.")
        self._beginne("", "")

        def lies() -> str | None:
            if da.wie == "einzeln":
                return self._gelesen()
            roh = self._kopiert(lage)
            h.taste("ctrl+Home", 1)
            return None if roh is None else einheitlich(roh)
        gleich = lambda t, soll: t is not None and (t == soll or da.wie == "einzeln" and t.rstrip() == soll.rstrip())  # noqa: E731
        jetzt = lies()
        if umbenannt and (da.nachher or jetzt) and not gleich(jetzt, da.nachher) and not gleich(jetzt, da.vorher):
            raise FalscheEingabe(f"Hier steht ein anderer Text als nach der Änderung in «{da.wo[1][:60]}»: Es ist ein anderer Reiter, oder es wurde weitergeschrieben. Zurückgenommen ist nichts. Neu ansehen.")
        if da.nachher and jetzt is not None and not gleich(jetzt, da.nachher):
            if gleich(jetzt, da.vorher):
                return "Der Text ist schon wieder, wie er war."
            weg = "; ".join(_kurz(da.vorher[s.ab:s.bis]) for s in da.stellen[:12])
            raise FalscheEingabe(f"Seither wurde im Text weitergeschrieben, Strg+Z nähme zuerst das zurück. Gelöscht oder ersetzt hatte ich: {weg}. Mit ersetzen lässt es sich wieder einfügen.")
        for nr in range(da.schritte + MEHR):
            self._noch_dort(wo, auch_umbenannt=True)  # kommt die erste Zeile zurück, heisst es wieder wie vorher
            h.taste("ctrl+z", 1)
            w.schlafe(0.05)
            if nr + 1 >= da.schritte and gleich(lies(), da.vorher):
                self._letzte = None
                w.protokoll.schreibe("text_zurueck", wie=da.wie, schritte=nr + 1)
                return "OK: zurückgenommen, der Text ist wieder genau, wie er war."
        raise FalscheEingabe("Strg+Z hat den alten Text nicht ganz zurückgebracht. Sehen Sie nach, und sagen Sie dem Nutzer, was fehlt.")
