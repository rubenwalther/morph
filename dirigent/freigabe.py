"""Entwurf zeigen und auf das Ja des Nutzers warten, gesprochen bei gehaltener Sprechtaste.

Es genügt "Ja", "Okay" oder "Mach", und dann geht es sofort los (`leicht`, seit 0.9.0). Wo der Nutzer vielleicht nicht zusieht oder jemand anderes mitredet
("Hör immer zu", lange Aufträge, verbundene Chats, Helfer, Vorgemerktes, Abläufe mit einem Ja), braucht es wie früher "abschicken", und danach bleiben
einige Sekunden zum Abbrechen. Was ohne Taste gesagt wird, gibt nie etwas frei: so kann weder ein Video noch die eigene Stimme etwas auslösen.
Anhalten kann es immer. Bei "Karten: Nur bei Wichtigem" genügt an jeder Karte im eigenen Auftrag ein gesprochenes "Ja" (`stimme`): Ob es sicher vom Nutzer kommt, prüft das Hauptprogramm
(Dirigent.wie_taste) und reicht es dann herein, als hätte er die Taste gehalten.
Steht auf der Karte eine ganze Sammlung (sammelkarte.py), nimmt "Ja, ausser die PDFs" etwas heraus: Ist es klar, steht einen Augenblick die neue Zahl da (AUSSER_S, so lange hält ein "Nein" noch an), und es geht mit dem
Rest los. Sonst fragt sie nochmals, nie mit mehr als vorher.

Der Countdown wartet nicht auf ein Ja: Die Karte zählt kurz herunter, dann wird ausgeführt, wenn nichts abbricht. Wann er gilt und wie lange er zählt,
entscheidet werkzeuge._wie_fragen. Verbotenes bleibt verboten, das entscheidet vorher der Pförtner.
"""
from __future__ import annotations

import queue
import re
import threading
import time

from .pfoertner import TERMINALS
from .machselber import MEINT, Freibrief, ja_zu_allem, mach_selber
from .sammelkarte import KLICK
from .texte import T, handlung, kartensatz
from .weiche import aenderung, bremst, draengt, fast_ja, fragt, freigabe_wort, ja_leicht, norm, unklar

# In diesen Programmen ist der Inhalt der Karte Code: feste Breite, damit l, I und 1 unterscheidbar bleiben
EDITOREN = {"code.exe", "cursor.exe", "devenv.exe", "idea64.exe", "webstorm64.exe", "clion64.exe", "pycharm64.exe"}
# Nur dort nennt der Inhalt der Karte den Knopf oder die Taste; sonst ist er der Text einer Nachricht oder eines Auftrags
HANDGRIFF = re.compile(r"\b(?:klick|click|taste|key)\b", re.I)
# Der Countdown läuft nie ab, solange jemand spricht: höchstens so lange, dann wartet die Karte auf ein Ja
REDEN_MAX_S, REDEN_NACHLAUF_S = 6.0, 0.3
# Hielt er den Countdown mit der Taste an, zählt ein Doppeltipp erst danach: Wer sie hastig mehrmals drückt, will anhalten und nicht zustimmen
ANHALTEN_S = 1.0
TASTENWORTE = ("Escape", "Sprechtaste", "push-to-talk")  # im Hinweis der Karte hervorgehoben, dazu der Name der Sprechtaste


def feste_schrift(aktion: str, ziel: str) -> bool:
    """Befehle und Code zeigt die Karte in fester Breite, alles andere (Mails, Nachrichten, Formulare) in normaler Schrift."""
    prozess = ziel.split(" · ")[0].strip().lower()
    return prozess in TERMINALS or prozess in EDITOREN or "terminal" in handlung(aktion).lower()


class Doppeltipp:
    """Zweimal kurz die Sprechtaste tippen. Lange Drücke (Sprechen) zählen nicht, und keiner, bei dem er schreibt: Die rechte Umschalttaste macht auch Grossbuchstaben.
    andere(): wie oft er schon eine andere Taste drückte."""

    def __init__(self, taste, kurz: float = 0.45, abstand: float = 0.7, erst_nach: float = 0.0, andere=lambda: 0):
        self.taste, self.kurz, self.abstand, self.ab = taste, kurz, abstand, time.monotonic() + erst_nach
        self.vorher, self.unten_seit, self.tipps = taste(), None, []
        self.andere, self.schon = andere, andere()

    def __call__(self) -> bool:
        an, jetzt = self.taste(), time.monotonic()
        if an and not self.vorher:
            self.unten_seit = jetzt if jetzt >= self.ab else None
        if not an and self.vorher and self.unten_seit is not None:
            kurz = jetzt - self.unten_seit <= self.kurz
            self.tipps = [t for t in self.tipps if jetzt - t <= self.abstand] + [jetzt] if kurz else []
            self.unten_seit = None
        self.vorher = an
        if (n := self.andere()) != self.schon:  # zuletzt: Kam der Buchstabe im selben Blick wie die Umschalttaste, gehört sie zu ihm
            self.schon = n
            self.vergiss()
        return len(self.tipps) >= 2

    def vergiss(self) -> None:
        self.unten_seit, self.tipps = None, []


class Freigabe:
    wunsch = ""  # was der Nutzer am Entwurf anders will, im Wortlaut ("Nein, schreib Dienstag"); nur mit Taste oder getippt
    selber = False  # sagte er dabei mit der Taste "Mach selber"? Dann gilt es auch für den Rest des Auftrags (werkzeuge.hand_frei)
    brief: Freibrief | None = None  # sagte er dabei mit der Taste "Ja zu allem, nur nichts löschen"? Auch das gilt für den Rest des Auftrags
    zu_allem = None  # von den Werkzeugen: ((Aktion, Ziel, Inhalt), (Freibrief) -> "ja", "nein" oder "fast"). Gehört, was auf genau dieser Karte steht, zu so einem Ja?
    _karte_jetzt: tuple | None = None  # Eine Karte wartet vielleicht, bis die eines Chats zu ist: Dessen Karte beantwortet sie nicht
    gewartet = False  # aus dem Countdown wurde eine wartende Karte ("Warte kurz")
    _trotzdem = False  # er gab schon einmal sein Ja, nur redete danach jemand weiter
    zaehlt = False  # läuft gerade etwas von selbst ab (Countdown, Bedenkzeit)? Dann reicht das Hauptprogramm jeden Satz hierher durch
    horcher = None  # vom Hauptprogramm (ton.Horcher), nur mit [freigabe] ja_ohne_taste
    weckname = None  # vom Hauptprogramm: () -> "Morph", für den Hinweis auf der Karte
    tippt = staticmethod(lambda: False)  # vom Hauptprogramm: Schreibt er gerade ins Eingabefeld (bedienung.py)? Dort heisst Escape "doch nicht schreiben"
    andere_tasten = staticmethod(lambda: 0)  # vom Hauptprogramm: wie oft er schon eine Taste drückte, mit der man schreibt
    geht_ohne_taste = False  # steht gerade eine Karte da, die "Morph, mach es trotzdem" freigeben darf? Ob es gilt, entscheidet das Hauptprogramm
    _ohne_taste = False
    hinaus = True  # geht mit dieser Karte vielleicht etwas nach aussen? Dann genügt es nicht, dass ein Browser nur dem Titel nach Musik spielt (ton.py)
    _alter_druck = False  # hielt er die Sprechtaste schon, bevor diese Karte kam? Was er dabei sagt, gilt etwas anderem
    stimme = False  # genügt an dieser Karte ein gesprochenes "Ja" ohne Taste und ohne seinen Namen ("Karten: Nur bei Wichtigem")? Ob es gilt, entscheidet das Hauptprogramm
    name_genuegt = staticmethod(lambda: False)  # vom Hauptprogramm: Kam der Auftrag ohne seinen Namen, und zählt an der Karte darum sein Name mit einem klaren Wort ("Morph, abschicken")?
    unwichtig = False  # wäre diese Karte bei "Karten: Nur bei Wichtigem" nicht gekommen? Dann hat sie einen dritten Knopf "Nicht mehr fragen"
    _leicht = False  # genügt an dieser Karte "Ja", und geht es danach sofort los?
    seit = -1e9  # seit wann die Karte wartet oder zählt: Ein "abschicken" von davor galt einer anderen
    gleich = False  # er klickte während des Countdowns auf "Nicht mehr fragen" (bedienung.py)
    sammlung = None  # was auf dieser Karte alles zusammen steht (sammelkarte.Sammlung); sagt er "ausser die PDFs", stehen darin danach nur noch die übrigen
    AUSSER_S = 1.2  # so lange sieht er nach "Ja, ausser die PDFs", was übrig bleibt, bevor es losgeht
    warum = ""  # vom Hauptprogramm: warum sein Ja eben nicht zählte. Steht dann oben im Hinweis der Karte, still: Seine Stimme fiele ihm beim nächsten Versuch ins Wort

    def __init__(self, buehne, mund, saetze: queue.Queue, taste_gedrueckt, stopp, warten_s: int, bedenkzeit_s: int, protokoll,
                 tastenname=None, esc=lambda: False, countdown_s: float = 3, redet=lambda: False, hallt=lambda: False,
                 taub=lambda: False):
        """tastenname: Name der Sprechtaste in Sätzen ("die rechte Umschalttaste"), als Text oder als Aufruf (dann in der
        Sprache, die gerade gilt); ohne: "die Sprechtaste" / "the push-to-talk key". redet(): spricht gerade jemand (Ohr.redet)?
        hallt(): klingt die eigene Stimme noch nach (Ohr.hallt)? taub(): liefert das Mikrofon gerade nichts (Ohr.taub)?"""
        self.redet, self.hallt, self.taub, self._redete = redet, hallt, taub, -1e9
        self.buehne, self.mund, self.saetze, self.taste, self.stopp = buehne, mund, saetze, taste_gedrueckt, stopp
        self._tastenname, self.esc = tastenname, esc
        self.warten_s, self.bedenkzeit_s, self.protokoll = warten_s, bedenkzeit_s, protokoll
        try:
            sekunden = float(countdown_s)
        except (TypeError, ValueError):
            sekunden = 3.0
        self.countdown_s = min(max(sekunden, 1.0), 10.0) if sekunden == sekunden else 3.0
        self._eine = threading.RLock()  # nie zwei Karten zugleich: Ein Ja gälte sonst vielleicht der falschen (Chats fragen aus eigenen Fäden)
        self.offen = False
        self.grund = ""  # warum die letzte Karte kein Ja bekam: "nein", "zeit" (niemand da) oder "stopp"

    @property
    def tastenname(self) -> str:
        n = self._tastenname
        try:
            n = n() if callable(n) else n
        except Exception:
            n = None
        return n if isinstance(n, str) and n else T("karte.sprechtaste")

    def _leeren(self) -> None:
        self.seit = time.monotonic()  # vor allem anderen: Sonst gälte ein Satz von eben noch der Karte davor und gäbe diese frei
        self.brief, self.gleich, self._nimmt_das_aus = None, False, False  # _nimmt_das_aus: "Ja zu allem, nur das nicht" ist ein Nein zu dieser Karte und gilt doch für den Rest
        self.wunsch, self.selber, self.gewartet, self._trotzdem, self._alter_druck = "", False, False, False, False
        while True:  # ein altes "abschicken" oder "nein" darf nie für die neue Karte gelten
            try:
                self.saetze.get_nowait()
            except queue.Empty:
                break

    def frage(self, aktion: str, ziel: str, inhalt: str, leicht: bool = False, ohne_taste: bool | str = False, stimme: bool = False, unwichtig: bool = False, sammlung=None) -> bool:
        """leicht: Mit gehaltener Taste genügt "Ja", "Okay" oder "Mach", und danach geht es sofort los. ohne_taste: Diese Karte darf auch das Weckwort mit einem klaren Satz
        freigeben ([freigabe] ja_ohne_taste); ob das gilt, prüft das Hauptprogramm (_ja_mit_namen). "bleibt hier": Es geht dabei sicher nichts nach aussen. stimme, unwichtig, sammlung: siehe oben."""
        with self._eine:
            self.stimme, self.unwichtig = stimme, unwichtig
            self._leicht, self._ohne_taste, self.hinaus = leicht, bool(ohne_taste), ohne_taste != "bleibt hier"
            self._karte_jetzt, self.sammlung = (aktion, ziel, inhalt), sammlung
            try:
                ja = self._frage_offen(aktion, ziel, inhalt)
            finally:
                self.sammlung = None
            if ja and sammlung is not None and sammlung.heraus and sammlung.art != "papierkorb":  # die Karte ist schon zu: Die neue Zahl steht an der Figur
                self.buehne.sende({"art": "sage", "text": sammlung.satz()})
            return ja

    def _frage_offen(self, aktion: str, ziel: str, inhalt: str) -> bool:
        self._leeren()
        self.offen, self.grund = True, "nein"
        try:
            ja = not self.stopp.is_set() and self._frage(aktion, ziel, inhalt)  # nach einem Stopp blitzt keine mehr auf, und er fragt nichts mehr
            self.grund = "" if ja else "stopp" if self.stopp.is_set() else self.grund
            if ja and (s := self.sammlung) is not None and s.art == "papierkorb":  # die Karte bleibt neben ihm stehen und zeigt, wie es vorangeht; das Weitere kommt von dateien.py
                self.buehne.sende({"art": "sammlung", "tu": "los", "id": s.id, "ids": s.nrn()})
            return ja
        finally:
            self.offen = self.zaehlt = self.stimme = self.unwichtig = False
            self.buehne.sende({"art": "karte_weg"})

    def _frage(self, aktion: str, ziel: str, inhalt: str, angehalten: bool = False) -> bool:
        """angehalten: Er hielt den Countdown eben mit der Taste an und redet wohl schon. Dann sagt er nichts."""
        if not self._ohne_taste or self.horcher is None:
            return self._warte_auf_ja(aktion, ziel, inhalt, angehalten)
        with self.horcher.waehrend():
            self.geht_ohne_taste = True
            try:
                return self._warte_auf_ja(aktion, ziel, inhalt, angehalten)
            finally:
                self.geht_ohne_taste = False

    def _nimmt_aus(self, text: str) -> str:
        """Er nimmt etwas von der Sammlung aus. "los": klar, der Rest gilt als bejaht. "nochmal": Die Karte fragt wieder, kleiner oder gleich. "nein" oder "" (davon sagt der Satz nichts)."""
        s = self.sammlung
        if s is None or (g := s.nimm_aus(text)) is None:
            return ""
        wie, rest = g
        self.protokoll.schreibe("freigabe_ausser", wie=wie, vorher=len(s.posten), nachher=len(rest.posten))
        s.posten, s.heraus = rest.posten, rest.heraus
        return wie

    def _warte_auf_ja(self, aktion: str, ziel: str, inhalt: str, angehalten: bool) -> bool:
        self.warum = ""
        print(T("kon.karte", aktion=aktion), flush=True)  # die App zeigt dann Bernstein (app.zustand liest beide Sprachen)
        kurzname = self.tastenname.removeprefix("die ")
        if not angehalten:  # sonst zählt sie, seit der Countdown begann: Die Aufnahme beginnt mit dem Druck, der ihn anhielt, und sein "Ja" gilt dieser Karte
            self.seit = time.monotonic()
        # aktion, ziel und inhalt kommen, wie sie gezeigt werden (Werkzeuge und Schwarm übersetzen die eigenen Teile vorher,
        # texte.karte); der Inhalt ist oft genau der Text, der getippt wird, und bleibt darum Wort für Wort
        satz = kartensatz(aktion)
        hinweis = "karte.angehalten" if angehalten else "karte.hinweis_stimme" if self.stimme else "karte.hinweis_leicht" if self._leicht else "karte.hinweis"
        mit_namen = " " + T("karte.hinweis_name", weck=self.weckname()) if self.geht_ohne_taste and self.weckname is not None and not angehalten and not self.stimme else ""
        if self.weckname is not None and self.name_genuegt() is True:
            mit_namen = " " + T("karte.hinweis_mit_namen", weck=self.weckname())
        karte = {"art": "karte", "rest": T("karte.rest"), "aktion": satz, "ziel": ziel, "inhalt": inhalt,
                 "hinweis": (h := T(hinweis, taste=kurzname))[:1].upper() + h[1:] + mit_namen, "fest": feste_schrift(aktion, ziel),
                 "tasten": [kurzname.removeprefix("the "), *TASTENWORTE], **({"unwichtig": True} if self.unwichtig else {}), **self._dazu(kurzname)}
        self.buehne.sende(karte)
        if not angehalten:  # nie "Ja" vorsagen: Sein eigenes Wort könnte sonst am Anfang der Aufnahme stehen
            self.mund.sage(kartensatz(aktion, gesprochen=True) if self._leicht else T("karte.bereit", aktion=aktion, taste=kurzname))
        ende = time.monotonic() + self.warten_s
        tipp, esc_vorher = Doppeltipp(self.taste, erst_nach=ANHALTEN_S if angehalten else 0.0, andere=self.andere_tasten), self.esc()
        while time.monotonic() < ende:
            if self.stopp.is_set():
                return False
            if self.warum:
                warum, self.warum = self.warum, ""
                self.buehne.sende({**karte, "hinweis": f"{warum} {karte['hinweis']}", "tasten": [warum.rstrip("."), *karte["tasten"]], "warum": warum})  # hervorgehoben wie eine Taste
            if self._alter_druck:
                self.seit, self._alter_druck = time.monotonic(), self.taste()
            esc, ja, schreibt = self.esc(), tipp(), self.tippt()
            if schreibt:
                tipp.vergiss()
            if esc and not esc_vorher and not schreibt:
                self.selber = False  # auch ein "Mach selber" von eben an dieser Karte
                self.protokoll.schreibe("freigabe_antwort", wort="nein", taste="escape")
                self.mund.sage(T("karte.verworfen"))
                return False
            esc_vorher = esc
            if ja and not schreibt:
                self.protokoll.schreibe("freigabe_antwort", wort="ja", taste="doppeltipp")
                return self._nach_dem_ja(aktion, ziel, inhalt)
            try:
                text, mit_taste, _ = self.saetze.get(timeout=0.03)
            except queue.Empty:
                continue
            was = handlung(aktion)
            if self.sammlung is not None and self.sammlung.klick(text):  # er klickte einen Eintrag an: heraus oder wieder hinein. Die Karte bleibt stehen
                self.protokoll.schreibe("freigabe_ausser", wie="klick", nachher=len(self.sammlung.posten))
                aktion, inhalt = self.sammlung.aktion(), self.sammlung.inhalt()
                karte = {**karte, "aktion": kartensatz(aktion), "inhalt": inhalt, **self._dazu(kurzname)}
                self.buehne.sende({"art": "sammlung", "tu": "posten", "id": self.sammlung.id, "ids": self.sammlung.nrn()})
                self.seit, ende = time.monotonic(), time.monotonic() + self.warten_s  # was er davor zu sagen begann, galt der alten Liste
                continue
            if aus := self._nimmt_aus(text) if mit_taste else "":
                if aus == "nein":
                    self.protokoll.schreibe("freigabe_antwort", wort="nein", taste=mit_taste)
                    return False
                kleiner = self.sammlung.aktion() != aktion
                aktion, inhalt = self.sammlung.aktion(), self.sammlung.inhalt()
                if aus == "los":
                    return self._bedenkzeit(aktion, ziel, inhalt, text)
                karte = {**karte, "aktion": kartensatz(aktion), "inhalt": inhalt, **self._dazu(kurzname, text)}
                self._altes_ja_weg()  # was er zur grösseren Karte sagte, gilt der kleineren nicht
                self.buehne.sende(karte)
                self.mund.sage(T("sammel.nochmal", rest=self.sammlung.wie_viele()) if kleiner else T("sammel.unklar"))
                self.seit, ende = time.monotonic(), time.monotonic() + self.warten_s
                continue
            davor, wort = self.brief, self._antwort_wort(text, mit_taste, f"{was} {inhalt}" if HANDGRIFF.search(was) else was)
            self.protokoll.schreibe("freigabe_antwort", wort=wort or "anderes", taste=mit_taste, gehoert=text[:30] if len(text) <= 30 else "(lang)")
            if wort == "nein":
                self.selber = False
                return False
            if wort == "ja" and mit_taste:
                return self._nach_dem_ja(aktion, ziel, inhalt)
            if wort == "warte":  # er liest noch: die Karte bleibt, und die Zeit beginnt neu
                ende = time.monotonic() + self.warten_s
            if wort != "gespraech":
                leise = "_leicht" if self._leicht and wort != "ja" else ""
                if self.brief is not None and self.brief is not davor:  # "Ja zu allem", aber das hier deckt es nie: Danach fragt er nur noch bei so etwas
                    self.mund.sage(T("karte.eigenes_ja"))
                    continue
                self.mund.sage(T({"ja": "karte.halten", "warte": "karte.ich_warte", "fast": f"karte.fast{leise}"}.get(wort, f"karte.nicht_verstanden{leise}"), taste=self.tastenname if wort == "ja" else kurzname))
        self.grund = "zeit"
        self.mund.sage(T("karte.verfallen"))
        return False

    def _antwort_wort(self, text: str, mit_taste: bool, karte: str) -> str:
        """Was der Satz für die wartende Karte heisst: "ja", "nein", "warte", "fast" (zugestimmt, aber nicht "abschicken" gesagt), "gespraech"
        (jemand redet im Zimmer, das ist keine Antwort) oder "". Merkt sich einen Wunsch zum Entwurf."""
        wort = freigabe_wort(text, karte)
        if not mit_taste and self.sammlung is not None and self.sammlung.nimm_aus(text) is not None:  # "Ja, ausser die PDFs" ist wie ein Ja: Ohne Taste genügt es hier nicht
            return "ja"
        if not mit_taste:  # ohne Taste zählt nur ein kurzes Nein: "Nein, ich glaube, das war gestern" gilt jemand anderem
            return "gespraech" if (wort == "nein" and len(norm(text)) > 30) or (not wort and bremst(text)) else wort or ("ja" if ja_leicht(text) else "")  # "Morph, ja": Er erfährt, dass es die Taste braucht
        selber, brief = mach_selber(text), ja_zu_allem(text)
        if selber == "ja" and brief is not None:  # "Ja, mach den Scheiss, hör auf mich zu fragen": Ja zu genau dieser Karte, auch wo "Ja zu allem" nie reicht, und für den Rest dieses Auftrags keine Fragen mehr
            self.selber = True
            if self._deckt() is not None:  # an der Karte eines Chats oder eines Helfers gibt es keinen Rest, der ihm gehört
                self._merke(brief)
            return "ja"
        if brief is not None:
            if (deckt := self._deckt()) is None:  # die Karte eines Chats, eines Helfers, eines Plans
                self.selber = self.selber or selber in MEINT
                return "fast"
            self._merke(brief)
            if (wort := deckt(brief)) == "nein":
                self.wunsch, self._nimmt_das_aus = text.strip(), True
            return wort
        self.selber = self.selber or selber in MEINT
        if wort in ("ja", "warte"):
            return wort
        if selber in ("fast", "frag", "klingt"):  # "Nein, mach du das", "Kannst du das nicht selber machen?": gemeint ist wohl ja, sicher ist es nicht. Verwerfen wäre das Gegenteil
            return "fast"
        if (self._leicht or self.stimme) and wort != "nein" and ja_leicht(text):
            return "ja"
        if wort != "nein" and draengt(text):  # "Das machst du", "Ich hab doch Ja gesagt"
            return "fast"
        self.wunsch = aenderung(text)
        if wort == "nein" or self.wunsch or bremst(text):  # "Schreib noch Grüsse drunter": dieser Entwurf ist es nicht
            return "nein"
        return "fast" if fast_ja(text) else ""

    def _dazu(self, taste: str = "", gehoert: str = "") -> dict:
        """Für eine Sammlung: was darauf steht, wie man es sagen könnte, und was er eben sagte."""
        if (s := self.sammlung) is None:
            return {}
        bsp, stellen = s.beispiel() if taste else "", {x: f"{{{x}}}" for x in "abc"}  # was dort hinkommt, setzt die Seite ein
        sagen = {"muster": T("sammel.sagen", **stellen) if self.stimme else (h := T("sammel.sagen_taste", taste=taste, **stellen))[:1].upper() + h[1:], "bsp": bsp}
        return {"sammlung": {**s.daten(), **({"sagen": sagen} if bsp else {}), **({"gehoert": " ".join(gehoert.split())[:200]} if gehoert else {})}}

    def _merke(self, brief: Freibrief) -> None:
        self.brief = brief if self.brief is None else self.brief.und(brief)

    def _deckt(self):
        return self.zu_allem[1] if self.zu_allem is not None and self.zu_allem[0] == self._karte_jetzt else None

    def _nein_gesagt(self) -> bool:
        """Hat er in der Bedenkzeit "nein" oder "warte" gesagt oder getippt, auch mitten im Satz, oder etwas gefragt ("Passt das?")? Auch ohne Taste,
        es macht nur sicherer. Es zählt jeder Satz, der schon da ist: Vor seinem "Nein" steht vielleicht einer aus dem Fernseher."""
        while True:
            try:
                text = self.saetze.get_nowait()[0]
            except queue.Empty:
                return False
            if bremst(text) or fragt(text) or self.sammlung is not None and (text.startswith(KLICK) or self.sammlung.nimm_aus(text) is not None):  # "Ja. Ausser die PDFs."
                return True

    def _nach_dem_ja(self, aktion: str, ziel: str, inhalt: str) -> bool:
        """Sein Ja an einer leichten Karte gilt sofort. Nur was er in diesem Augenblick noch dagegen sagte oder drückte, geht vor."""
        if self.sammlung is not None and not self.sammlung.posten:  # er hat alles herausgenommen
            self.mund.sage(T("karte.verworfen"))
            return False
        if not self._leicht:
            return self._bedenkzeit(aktion, ziel, inhalt)
        if self.stopp.is_set() or self.esc() or self._nein_gesagt():
            return self._zurueckgenommen()
        return True

    def _zurueckgenommen(self) -> bool:
        """Er sagte Ja und nahm es gleich zurück: Dann gilt auch nicht mehr, was er mit dem Ja erlaubte ("Mach selber", "Ja zu allem")."""
        self.selber, self.brief = False, None
        self.mund.sage(T("karte.abgebrochen"))
        return False

    def _bedenkzeit(self, aktion: str, ziel: str, inhalt: str, gehoert: str = "") -> bool:
        """gehoert: "Ja, ausser die PDFs". Dann steht kurz da, was übrig bleibt, auch wo ein blosses Ja sofort gälte."""
        dauer = min(self.AUSSER_S, self.bedenkzeit_s) if gehoert and self._leicht else self.bedenkzeit_s
        self.buehne.sende({"art": "karte", "rest": T("karte.rest"), "aktion": T("karte.wird_ausgefuehrt", aktion=aktion), "ziel": ziel,
                           "inhalt": inhalt, "hinweis": T("karte.taste_bricht_ab"), "sekunden": dauer,
                           "fest": feste_schrift(aktion, ziel), "tasten": [*TASTENWORTE], **self._dazu(gehoert=gehoert)})
        losgelassen, ende = False, time.monotonic() + dauer
        self._redete, self.zaehlt = -1e9, True
        while time.monotonic() < ende or (not self._trotzdem and (self._noch_am_reden() or not self.saetze.empty())):  # nie mitten in sein "Halt" hinein
            if time.monotonic() >= ende + REDEN_MAX_S:  # er redet und redet: nochmals fragen. Sein zweites Ja gilt auch, wenn weiter jemand spricht (Fernseher)
                self._trotzdem = True
                return self._doch_warten(aktion, ziel, inhalt, False)
            self._noch_am_reden()
            gedrueckt = self.taste()
            if self.stopp.is_set() or self.esc() or (losgelassen and gedrueckt) or self._nein_gesagt():
                return self._zurueckgenommen()
            losgelassen = losgelassen or not gedrueckt
            time.sleep(0.03)
        return not self._nein_gesagt() or self._zurueckgenommen()  # was eben noch ankam

    # -- Countdown (wann: Werkzeuge._wie_fragen) --------------------------------------------------------------------------
    def countdown(self, aktion: str, ziel: str, inhalt: str, uebernommen=lambda: False, sekunden: float | None = None, leicht: bool = False, ohne_taste: bool | str = False, ansage: str = "",
                  stimme: bool = False, unwichtig: bool = False) -> bool:
        """Kein Warten auf ein Ja: Die Karte sagt, was gleich geschieht, mit ablaufendem Balken, danach True.
        Abbruch (False): Notstopp, Escape, gesprochenes oder getipptes "nein", "verwerfen" oder "stopp". Nimmt der Nutzer die Maus, und bei jedem anderen Satz,
        der nicht "mach weiter" heisst, wird daraus eine wartende Karte. Die Sprechtaste (auch schon gehalten) bricht ab; mit `leicht` hält sie nur an:
        Dann zählt, was er sagt, "Ja" oder "Nein, ...". Gesprochen wird dabei nichts, und er beginnt erst, wenn die eigene Stimme schweigt: Solange
        sie läuft, würde ein "nein" ohne Taste überhört. `sekunden`: nur für diese Karte (selbst verlangt und Helfer des Schwarms: 1 s), 1 bis 10.
        `ansage`: ein kurzer Satz davor, an wen es geht; erst danach zählt sie."""
        with self._eine:
            self.stimme, self.unwichtig = stimme, unwichtig
            self._leicht, self._ohne_taste, self.hinaus = leicht, bool(ohne_taste), ohne_taste != "bleibt hier"
            self._karte_jetzt = aktion, ziel, inhalt
            return self._countdown_offen(aktion, ziel, inhalt, uebernommen, sekunden, ansage)

    def _countdown_offen(self, aktion: str, ziel: str, inhalt: str, uebernommen, sekunden: float | None, ansage: str = "") -> bool:
        self._leeren()
        self.offen, self.grund = True, "nein"
        try:
            if self.stopp.is_set():
                self.grund = "stopp"
                return False
            s = self.countdown_s if sekunden is None else min(max(float(sekunden), 1.0), 10.0)
            self.zaehlt = True  # schon jetzt: Ruft er in die Ansage hinein "Nein", gilt das ihr
            if ansage:
                self.mund.sage(ansage)
            grund = self._schweigt(uebernommen)
            self._altes_ja_weg()
            self.seit, self._alter_druck = time.monotonic(), self.taste()
            ja = self._countdown(aktion, ziel, inhalt, uebernommen, s, grund)
            if not ja and not self._nimmt_das_aus:  # "Ja zu allem", und dann an derselben Karte "Nein, stopp" oder Escape: Er nahm es zurück
                self.selber, self.brief = False, None
            self.grund = "" if ja else "stopp" if self.stopp.is_set() else self.grund
            return ja
        finally:
            self.offen = self.zaehlt = self.stimme = self.unwichtig = False
            self.buehne.sende({"art": "karte_weg"})

    def _schweigt(self, uebernommen) -> str:
        """Wartet, bis die eigene Stimme fertig ist: Über sie hinweg überhörte er ein "Nein", erst danach zählt er. Griff er dabei ein, sagt es, womit: Tippte er nur kurz, ist die Taste gleich wieder oben."""
        while self._spricht_selbst():
            if grund := self._abbruch(uebernommen):
                return grund
            time.sleep(0.03)
        return ""

    def _altes_ja_weg(self) -> None:
        """Bis hierher war die Karte nicht zu sehen: Ein "Okay" von eben galt ihr nicht. Alles andere bleibt, ein "Nein" hält an."""
        rest = []
        while not self.saetze.empty():
            rest.append(self.saetze.get_nowait())
        for satz in rest:
            if freigabe_wort(satz[0]) != "ja" and not ja_leicht(satz[0]):
                self.saetze.put(satz)

    def _spricht_selbst(self) -> bool:
        spricht = getattr(self.mund, "spricht", None)
        return (spricht is not None and spricht.is_set()) or self.hallt()

    def _karte_fehlt(self) -> bool:
        fehlt = getattr(self.buehne, "fehlt", None)
        return fehlt is not None and fehlt() is True

    def _noch_am_reden(self) -> bool:
        """Redet jemand, oder kam das Gesagte eben erst an? Der Nachlauf deckt den Weg vom Ohr bis hierher."""
        if self.redet():
            self._redete = time.monotonic()
        return time.monotonic() - self._redete < REDEN_NACHLAUF_S

    def _doch_warten(self, aktion: str, ziel: str, inhalt: str, mit_taste) -> bool:
        """Aus dem Countdown wird eine wartende Karte: Jetzt braucht es sein Ja."""
        self.protokoll.schreibe("freigabe_antwort", wort="warte", taste=mit_taste)
        self.gewartet, self.zaehlt = True, False
        return self._frage(aktion, ziel, inhalt, angehalten=mit_taste == "sprechtaste")

    def _abbruch(self, uebernommen) -> str:
        if self.stopp.is_set():
            return "stopp"
        if self.esc():
            return "escape"
        if self.taste():
            return "sprechtaste"
        if uebernommen():
            return "maus"
        return ""

    def _countdown(self, aktion: str, ziel: str, inhalt: str, uebernommen, s: float, eben: str = "") -> bool:
        """eben: womit er schon in die Ansage davor eingriff (_schweigt)."""
        print(T("kon.karte_countdown", s=f"{s:g}", aktion=aktion), flush=True)  # die App zeigt dann Bernstein
        self.buehne.sende({"art": "karte", "rest": T("karte.rest"), "aktion": kartensatz(aktion, gleich=True), "ziel": ziel,
                           "inhalt": inhalt, "hinweis": T("karte.countdown_hinweis"), "sekunden": s,
                           "fest": feste_schrift(aktion, ziel), "tasten": [*TASTENWORTE], **({"unwichtig": True} if self.unwichtig else {})})
        ende, gezeigt, self._redete = time.monotonic() + s, False, -1e9
        while True:
            grund = eben or self._abbruch(uebernommen)  # zuerst prüfen, dann erst auf die Uhr sehen: der letzte Blick zählt
            if grund == "sprechtaste" and self._leicht:
                return self._doch_warten(aktion, ziel, inhalt, grund)
            if grund == "maus":  # kein Nein und kein Stopp: Sie zählt nicht weiter herunter, sondern wartet auf sein Wort. Von selbst geht dann nichts mehr hinaus
                return self._doch_warten(aktion, ziel, inhalt, grund)
            if grund:
                self.protokoll.schreibe("freigabe_antwort", wort="abgebrochen", taste=grund)
                if grund != "stopp":
                    self.mund.sage(T("karte.abgebrochen"))
                return False
            if self.taub() or self._karte_fehlt():  # das Mikrofon ist weg oder wird neu geöffnet: Ein "Nein" käme nie an. Oder die Anzeige startet eben neu: Niemand sieht, was gleich geschieht
                return self._doch_warten(aktion, ziel, inhalt, False)
            if self._spricht_selbst():  # eine Ansage mitten hinein (Schwarm): danach von vorn
                return self._countdown(aktion, ziel, inhalt, uebernommen, s, self._schweigt(uebernommen))
            if time.monotonic() >= ende:
                if not self._noch_am_reden() and self.saetze.empty():
                    break
                if time.monotonic() >= ende + REDEN_MAX_S:  # er redet und redet: im Zweifel nie von selbst
                    return self._doch_warten(aktion, ziel, inhalt, False)
                if not gezeigt:
                    gezeigt = True
                    self.buehne.sende({"art": "karte", "rest": T("karte.rest"), "aktion": kartensatz(aktion), "ziel": ziel, "inhalt": inhalt, "hinweis": T("karte.hoert_zu"),
                                       "fest": feste_schrift(aktion, ziel), "tasten": [*TASTENWORTE]})
            else:
                self._noch_am_reden()
            try:
                text, mit_taste, _ = self.saetze.get(timeout=0.03)
            except queue.Empty:
                continue
            if self.gleich and not bremst(text):  # "Nicht mehr fragen" angeklickt: Er will nicht auch noch zusehen, wie sie abläuft
                self.protokoll.schreibe("freigabe_antwort", wort="ja", taste="klick")
                return True
            if mit_taste and self.stimme and (ja_leicht(text) or freigabe_wort(text) == "ja"):  # "Ja", während sie zählt: Worauf sollte er noch warten?
                if (brief := ja_zu_allem(text)) is not None and self._deckt() is not None:
                    self._merke(brief)
                self.protokoll.schreibe("freigabe_antwort", wort="ja", taste=True)
                return True
            if mit_taste and (deckt := self._deckt()) is not None and (brief := ja_zu_allem(text)) is not None:  # getippt, während es zählt: Es zählt weiter, ausser er nahm genau das aus
                self._merke(brief)
                if deckt(brief) != "nein":
                    continue
                self.wunsch, self._nimmt_das_aus = text.strip(), True
                self.protokoll.schreibe("freigabe_antwort", wort="abgebrochen", taste=True)
                self.mund.sage(T("karte.abgebrochen"))
                return False
            if freigabe_wort(text) == "warte":  # nicht von selbst weiter: Jetzt braucht es sein Ja, wie bei jeder wartenden Karte
                return self._doch_warten(aktion, ziel, inhalt, mit_taste)
            if bremst(text):  # Abbrechen gilt auch ohne Taste und mitten im Satz ("Nein, schreib Dienstag"): es macht nur sicherer
                self.wunsch = aenderung(text) if mit_taste else ""
                self.protokoll.schreibe("freigabe_antwort", wort="abgebrochen", taste=mit_taste,
                                        gehoert=text[:30] if len(text) <= 30 else "(lang)")
                self.mund.sage(T("karte.abgebrochen"))
                return False
            if unklar(text):
                return self._doch_warten(aktion, ziel, inhalt, mit_taste)
        self.protokoll.schreibe("freigabe_antwort", wort="countdown", taste="")
        return True
