"""Lange Aufträge erkennt er selbst, ohne dass man sie so nennt und ohne eine Frage davor.

Der eine Weg fürs Dranbleiben, wie auch immer man es sagt: "Bleib dran", "... und hör nicht auf, bis es klappt", "Zieh das durch", "Langer Auftrag: ...". Nur der
ausdrückliche Persistent-Modus geht darüber hinaus, ohne Grenze für Zeit und Kosten.

Jeder Auftrag beginnt gewöhnlich. Lang wird er, sobald eines davon zutrifft: Claude meldet mit `stand` seine Schritte (meist schon in der ersten Antwort, zusammen mit
dem ersten Handgriff), er stösst an die Zeitgrenze, oder der Nutzer sagt "Bleib dran". Klingt schon der Satz danach ("alle Rechnungen ... in eine Tabelle"), bekommt
Claude einen halben Satz dazu mit; dauert es unerwartet lange, erinnert ihn das Programm einmal. Das kostet nie eine eigene Runde.

Dann geht es in Durchgängen weiter (dauer.py, mit dessen Grenzen), bis alles getan und am Ergebnis nachgesehen ist. Rechte gibt das keine: Er behält, was sein
Auftrag hatte, und sieht der Nutzer nicht mehr zu, wartet jede Karte. Kam er ohne Sprechtaste, fragt er am Ende der gewöhnlichen Zeit einmal, ob er dranbleiben soll.
"""
from __future__ import annotations

import re
import time

from .dauer import OHNE_AUSWEG, Stand, gibt_auf
from .texte import T
from .weiche import NUR_ERWAEHNT

ERINNERE_NACH_S, ERINNERE_AB = 40.0, 8  # so lange und so viele Handgriffe ohne Plan: Dann ist es ein längerer Auftrag, und Claude erfährt es einmal
FRISCH_S = 600.0  # so lange nach dem Ende meint "Bleib dran" noch den letzten Auftrag

# Was sicher nach mehreren Schritten klingt. Im Zweifel nicht: Claude merkt es auch selbst, und ein kurzer Auftrag soll kurz bleiben
_ARBEIT = (r"(?:sortier|umbenenn|benenn|durchgeh|geh|prüf|kontrollier|les|lies|zusammenfass|fass|übersetz|konvertier|wandl|herunterlad|lad|kopier|verschieb|trag|eintrag|füll|ausfüll|beantwort|bewert|"
           r"such|find|sammel|sammle|list|schreib|vergleich|recherchier|sort|renam|check|review|read|summari[sz]|translat|convert|download|copy|mov|fill|answer|collect|compar|research|go\s+through)\w*")
_VIELE = (r"\b(?:alle[nr]?|jede[nrsm]?|sämtliche[nr]?|all(?:\s+(?:the|my|of))?|every|each)\b(?!\s+(?:\w+\s+)?(?:fenster|tabs?|programme|bildschirme|windows|apps|screens|zeichnungen|drawings)\b)")
_ZEICHEN = [re.compile(m, re.I) for m in (
    rf"\b{_ARBEIT}\b.{{0,60}}{_VIELE}\s+\w+", rf"{_VIELE}\s+\w+.{{0,60}}\b{_ARBEIT}\b",
    r"\b(?:nacheinander|eine[nrs]?\s+nach\s+(?:der|dem)\s+ander\w*|der\s+reihe\s+nach|one\s+(?:by|after)\s+(?:one|the\s+other|another))\b",
    rf"\b{_ARBEIT}\b.*\b(?:und|and)\b.*\b(?:in|als|into|as)\s+(?:eine[nr]?|die|meine|a|an|the|my)\s+(?:\w+\s+)?(?:tabelle|liste|excel\w*|übersicht|dokument|word\w*|table|list|spreadsheet|sheet|overview|document)\b",
    r"(?=(?:\S+\s+){14,}).*(?:\b(?:dann|danach|anschliessend|zum\s+schluss|then|after\s+that|finally)\b.*){2,}")]
_NUR_REDEN = re.compile(r"\b(?:lies|read)\b.*\b(?:vor|aloud|out\s+loud)\b|^\W*(?:erklär|explain|was|wie|warum|wieso|what|how|why)\w*\b", re.I)
HINWEIS = ("\n(Hinweis des Programms: Das klingt nach mehreren Schritten. In Ihrer ersten Antwort ein halber Satz, was Sie vorhaben und dass es dauert, dazu `stand` mit den Schritten und gleich "
           "der erste Handgriff.)")
HINWEIS_BLEIB = ("\n(Hinweis des Programms: Der Nutzer will, dass Sie dranbleiben, bis es geschafft ist. Klappt ein Weg nicht, nehmen Sie einen anderen, statt aufzuhören; braucht es mehrere "
                 "Schritte, melden Sie sie mit `stand`.)")
ERINNERUNG = "[Hinweis des Programms] Dieser Auftrag wird länger: Rufen Sie zusammen mit dem nächsten Handgriff `stand` auf, mit dem, was erledigt und was noch offen ist. Sind es immer dieselben Handgriffe, machen Sie den Rest in einer `folge`."


def klingt_lang(text: str) -> bool:
    return 5 <= len(text.split()) and not NUR_ERWAEHNT.search(text) and not _NUR_REDEN.search(text) and any(m.search(text) for m in _ZEICHEN)


class Lang:
    """d: das Hauptprogramm. Alles hier läuft im Faden des Auftrags; bleib() und erinnere() kommen von aussen dazu."""

    def __init__(self, d):
        self.d = d
        self.bleibt = False  # "Bleib dran" für diesen Auftrag
        self.frage = ""  # "Soll ich dranbleiben?", nach dem Schlusssatz
        self._taste, self._erinnert, self._seit, self._gehoert = False, True, 0.0, ""
        self._seine = ""  # sein letzter Auftrag, wenn er ihn mit Taste oder getippt gab
        self._vom_chat: tuple | None = None  # der Eintrag im Verlauf, den ein Chat verlangte: Daran bleibt er auf ein Wort des Nutzers nicht dran, denn es sind nie dessen Worte

    # -- ein Auftrag ----------------------------------------------------------------------------------------------------------
    def _kann(self) -> bool:
        d = self.d
        return getattr(d, "dauer", None) is not None and d.weg != "lokal" and not getattr(d, "_ablauf_laeuft", False) and getattr(d.werkzeuge, "erlaubnis", None) is None and \
            not getattr(d.chat, "vom_chat", False)

    def auftrag(self, text: str, markierung=None, bleibt: bool = False):
        """bleibt: Er verlangte schon in diesem Satz, dass er dranbleibt (mit Sprechtaste oder getippt)."""
        d = self.d
        self.bleibt, self.frage, self._taste = False, "", getattr(d, "_auftrag_mit_taste", False) is True
        self._seine = text.strip() if self._taste else ""
        if markierung is None and self._kann() and d._grenzenlos():
            return self._persistent(text)
        if (strom := getattr(d, "strom", None)) is not None:
            strom.beginne(getattr(d.mund, "zeigt_mit", False) and d.weg != "lokal" and not d.chat.vom_chat)
        if not self._kann():
            e = d.hirn.auftrag(text, markierung=markierung)
            if getattr(d.chat, "vom_chat", False) and d.hirn.verlauf and d.hirn.verlauf[-1][1] == text:  # im Verlauf stünde es sonst zehn Minuten lang als Satz des Nutzers
                d.hirn.verlauf[-1] = (d.hirn.verlauf[-1][0], f"(verlangte ein Chat, nicht er selbst) {text}", *d.hirn.verlauf[-1][2:])
                self._vom_chat = d.hirn.verlauf[-1][:2]
            return e
        self.bleibt, self._erinnert, self._seit = bleibt, False, time.monotonic()
        d.dauer.beginne(text)
        fertig = False
        try:
            zusatz = HINWEIS_BLEIB if bleibt else HINWEIS if klingt_lang(text) else ""
            e = d.hirn.auftrag(text + zusatz, markierung=markierung)
            if zusatz and d.hirn.verlauf:
                d.hirn.verlauf[-1] = (d.hirn.verlauf[-1][0], text, *d.hirn.verlauf[-1][2:])
            e = self._getan(e) or (self._durchgaenge(text, erstes=e) if self._geht_weiter(e) else self._getan(e, nachgesehen=False) or e)
            fertig = e.art == "fertig"
            return e
        finally:
            self._erinnert = True
            d.dauer.lass(fertig)

    def _persistent(self, text: str):
        """Persistent-Modus: jeder Auftrag, bis er erledigt ist, ohne Grenze für Zeit, Durchgänge und Kosten je Auftrag."""
        d = self.d
        if (strom := getattr(d, "strom", None)) is not None:
            strom.beginne(False)  # viele Durchgänge: Er redet erst am Schluss
        davor = list(d.hirn.verlauf)
        try:
            e = self._wach(lambda: d.dauer.lauf(text, modus=True), davor, text)
        finally:
            d._persistent_zeigen()
        if (n := len(d.dauer.ergebnisse)) > 1:
            d.protokoll.schreibe("persistent", art=e.art, durchgaenge=n, usd=round(e.usd, 4))
        return e

    def _wach(self, lauf, davor: list, text: str):
        """Mehrere Durchgänge, und der PC schläft dabei nicht ein. Gibt ein Ergebnis wie ein einziger Auftrag; im Gespräch bleibt sein Satz, nicht die Anweisungen je Durchgang."""
        from dataclasses import replace
        d = self.d
        wach = getattr(getattr(d, "w", None), "wach_halten", lambda an: None)
        d.protokoll.schreibe("wach_halten", ok=wach(True))  # ok False: Windows hat abgelehnt
        try:
            art, satz = lauf()
        finally:
            wach(False)
        alle = d.dauer.ergebnisse
        d.hirn.verlauf = (davor + [(time.monotonic(), text, satz)])[-3:]
        werte = [e.gegenwert for e in alle if e.gegenwert is not None]
        summe = {n: sum(getattr(e, n) for e in alle) for n in ("runden", "usd", "sekunden", "ein", "aus")}
        return replace(alle[-1], art=art, text=satz, gegenwert=sum(werte) if werte else None, **summe)

    def _getan(self, e, nachgesehen: bool = True):
        """Claude meldete, alles sei getan, und der Durchgang endete danach doch an einer Grenze oder mit einem Fehler: Zu tun ist nichts mehr, also gilt es als erledigt. Sonst None.
        nachgesehen False: Offen ist nichts mehr, nur das Nachsehen am Ergebnis fehlte ihm noch. Arbeitete er nach der Meldung noch weiter, gilt sie nicht mehr (dauer.ueberholt)."""
        from dataclasses import replace
        d, dauer = self.d, self.d.dauer
        s = dauer.stand
        getan = s.fertig or not nachgesehen and e.art != "abgelehnt" and (s.erledigt or s.wartet) and not s.offen
        if e.art in ("fertig", "gestoppt") or d.stopp.is_set() or not (dauer.selbst and getan) or dauer.ueberholt(e):
            return None
        self.frage = ""
        d.protokoll.schreibe("getan_trotz", art=e.art, erledigt=len(dauer.stand.erledigt), wartet=len(dauer.stand.wartet))
        art, satz = dauer.ende(e)
        if d.hirn.verlauf:  # sonst läse Claude beim nächsten Satz, es sei nicht fertig geworden
            d.hirn.verlauf[-1] = (*d.hirn.verlauf[-1][:2], satz)
        return replace(e, art=art, text=satz)

    def _geht_weiter(self, e) -> bool:
        """Nach dem ersten Durchgang: Ist noch etwas zu tun, und darf er dranbleiben?"""
        d, dauer = self.d, self.d.dauer
        if d.stopp.is_set() or e.art in ("gestoppt", "abgelehnt") or any(w in e.text for w in ("Kostengrenze", "Kontingent ist gerade")) or (e.art == "grenze" and not e.runden):
            return False
        if e.art == "fehler" and any(w in e.text for w in OHNE_AUSWEG):
            return False
        if e.art == "fertig" and dauer.wartet_auf == "danach":  # das Programm wartet daneben, und dann geht es von selbst weiter
            return False
        offen = dauer.selbst and bool(dauer.stand.offen) and not dauer.stand.fertig and not dauer.still_erledigt()
        aufgegeben = self.bleibt and e.art == "fertig" and not (dauer.selbst and not offen) and gibt_auf(e.text) and not dauer.frage_erlaubt()
        if not (offen or e.art == "grenze" or aufgegeben or e.art == "fehler" and self.bleibt):
            return False
        if self._taste or self.bleibt:
            return True
        self.frage = "" if e.text.rstrip(" \"»”)").endswith("?") else T("lang.soll_ich")  # fragte Claude selbst etwas, ist das die Frage
        return False

    def _durchgaenge(self, text: str, erstes=None, letzter: str = ""):
        """Der Rest in weiteren Durchgängen (dauer.py, mit dessen Grenzen)."""
        d, dauer = self.d, self.d.dauer
        dauer.werde_lang()
        if erstes is not None and not d.werkzeuge.gerade.angekuendigt:
            d.dauert_es(T("lang.laenger"))
        self._gehoert = ""
        if (strom := getattr(d, "strom", None)) is not None:
            if erstes is not None and strom.schon:  # was von seinem letzten Satz schon zu hören war
                self._gehoert = " ".join(erstes.text.split()).removesuffix(strom.rest(erstes.text)).strip()
            strom.beginne(False)  # viele Durchgänge: Er redet erst am Schluss
        try:
            e = self._wach(lambda: dauer.lauf(erstes=erstes, letzter=letzter), list(d.hirn.verlauf)[:-1 if erstes is not None else None], text)
        finally:
            if d.persistent():  # der wievielte Anlauf es war, steht dann an der Figur
                d._persistent_zeigen()
        d.protokoll.schreibe("lang", art=e.art, durchgaenge=len(dauer.ergebnisse), offen=len(dauer.stand.offen), erledigt=len(dauer.stand.erledigt), wartet=len(dauer.stand.wartet))
        return e

    def ungesagt(self, text: str) -> str:
        """Der Teil seiner Frage, den noch niemand hörte."""
        text = " ".join(text.split())
        return text.removeprefix(self._gehoert).strip() if self._gehoert else text

    # -- "Bleib dran" -------------------------------------------------------------------------------------------------------------
    def bleib(self) -> None:
        """Während er arbeitet: Es gilt diesem Auftrag. Rechte gibt es keine dazu."""
        self.bleibt = True

    def letzter(self, angehalten: bool = False) -> tuple[str, str, Stand | None] | None:
        """(Auftrag, was herauskam, Stand, wenn etwas offen blieb) des eben beendeten Auftrags; None, wenn es zu lange her ist. angehalten: der liegen gebliebene, wie lange
        auch immer das her ist, auch vor einem Neustart ("Langer Auftrag weiter")."""
        v, stand = getattr(getattr(self.d, "hirn", None), "verlauf", None), self.d.dauer.pausiert() if getattr(self.d, "dauer", None) is not None else None
        if angehalten:
            return None if stand is None else (stand.ziel, v[-1][2] if v and v[-1][1].strip() == stand.ziel else "", stand)
        if not v or time.monotonic() - v[-1][0] > FRISCH_S or tuple(v[-1][:2]) == self._vom_chat:
            return None
        return v[-1][1], v[-1][2], stand if stand is not None and stand.ziel == v[-1][1].strip() else None

    def blieb_liegen(self) -> bool:
        """Hörte der letzte Auftrag auf, bevor alles getan war?"""
        davor = self.letzter()
        return davor is not None and davor[2] is not None

    def weitermachen(self, satz: str, angehalten: bool = False):
        """"Bleib dran" nach dem Ende: Der letzte Auftrag geht dort weiter, wo er aufhörte. None, wenn es keinen gibt."""
        d = self.d
        if (davor := self.letzter(angehalten)) is None or not self._kann():
            return None
        ziel, kam, stand = davor
        self.bleibt, self.frage, self._erinnert = True, "", True
        d.dauer.beginne(ziel)
        d.dauer.werde_lang(stand)
        if stand is not None:
            d.dauer._zuvor = None  # er selbst war der angehaltene
        if d.hirn.verlauf and d.hirn.verlauf[-1][1].strip() == ziel.strip():
            d.hirn.verlauf = d.hirn.verlauf[:-1]
        d.werkzeuge.hoere(ziel if ziel.strip() == self._seine else satz)  # seine Worte von damals gelten weiter: Welche Befehle nannte er selbst? Kamen sie ohne Taste, kann es ein Video gewesen sein
        fertig = False
        try:
            e = self._durchgaenge(ziel, letzter=f"{kam}\nDer Nutzer sagt dazu: «{satz}» Sehen Sie nach, was noch fehlt.".strip())
            fertig = e.art == "fertig"
            return e
        finally:
            d.dauer.lass(fertig)

    # -- von den Werkzeugen gefragt --------------------------------------------------------------------------------------------------
    def erinnere(self) -> str:
        """Mit dem nächsten Ergebnis an Claude: Es dauert schon länger, und noch steht kein Plan da. Höchstens einmal je Auftrag."""
        self.d.dauer.takt()
        w = self.d.werkzeuge
        if self._erinnert or self.d.dauer.dran or len(w.getan) < ERINNERE_AB or time.monotonic() - self._seit - w.fremdzeit() < ERINNERE_NACH_S:
            return ""
        self._erinnert = True
        self.d.protokoll.schreibe("lang_erinnert", handgriffe=len(w.getan))
        return ERINNERUNG
