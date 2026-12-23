"""Was zwischen den Aufträgen stört: Sätze, die während der Arbeit verloren gingen, ein "ja", das niemand annahm, Fragen nach Morph selbst.

- Spricht der Nutzer, während ein Auftrag läuft, wird der Satz vorgemerkt und danach ausgeführt. Der Nutzer sieht dann vielleicht nicht mehr
  zu, darum gibt es dafür nie einen Countdown, immer die wartende Karte (nur_karte). "Stopp" und die Maus löschen, was vorgemerkt ist.
- Braucht etwas die Sprechtaste, muss er den Satz nicht wiederholen: "ja" genügt (Angebot). Was ihm mehr erlaubt, braucht auch dafür die Taste, und ein
  "ja" ohne Taste gibt einem Auftrag nie deren Rechte.
- Nach einer Rückfrage hört er kurz ohne Weckwort auf die Antwort. Was dort ohne Taste kommt, hat dieselben Rechte wie nach dem Weckwort.

Ein eigener Faden nur zum Nachholen. d: das Hauptprogramm (__main__.Dirigent).
"""
from __future__ import annotations

import re
import threading
import time

from . import __version__, tempo
from . import konfig as konfigmodul
from . import bewegung, sofort, sprachwahl, stimmen, texte
from .gewohnheiten import zuruf
from .hilfe import ANGEBOTE
from .texte import T
from .verhoert import meinte
from .weiche import ICH_MEINTE, Befehl, ja_ohne_taste, ja_zum_angebot, lieber_nicht, nein_zum_angebot, norm, nur_gehoert, nur_mit_taste, ohne_weckwort, ohne_weckworte, soll_warten, stopp_am_anfang, verstehe

VORGEMERKT_MAX = 5
ALT_S = 600  # so lange nach dem Satz führt er ihn noch aus, danach fragt er zuerst
EBEN_S = 3  # nur "Stopp, nimm die andere" läuft so schnell an, dass der Satz noch als eben gesagt gilt; alles Vorgemerkte sonst: nie ein Countdown
ANGEBOT_S = 60
FRAGE_S = 12  # nach einer Rückfrage: so lange gilt ein Satz ohne Weckwort als Antwort
FRISCH_S = 600  # so lange weiss Claude noch, worum es ging (hirn: Verlauf)
EIGENE = frozenset({"hilfe", "stand", "warum", "langsam", "version", "dank", "still", "lassen", "dran", "stimme", "grund", "hier", "knapp", "eigene", "bleib"})
# Während ein Auftrag läuft, sofort: zeigt nur etwas, oder macht es sicherer. Alles andere wird vorgemerkt
SOFORT = EIGENE | {"kosten", "kontingent", "speicher", "wischen", "videomodus", "denken", "aussehen"}
SOFORT_AUCH = frozenset({("zettel", "an"), ("zettel", "aus"), ("zettel", "griff"), ("persistent", "aus"), ("ohr", "morph"), ("zahlwoerter", "an"), ("chat", "aus"), ("chat", "stand"),
                         *(("sofort", x) for x in sofort.NEBENHER)})  # sofort.gilt lässt sie nur durch, solange er bloss redet
NUR_JA = frozenset({"ja", "ja ja", "jo", "jep", "ja klar", "ja genau", "yes", "yeah", "yep"})  # mitten in der Arbeit, ohne dass er etwas fragte
WARTET_S = 45  # "Warte mal" auf seine Frage: so lange gilt sie dann noch
BESPRECHUNG = ("zoom", "teams", "webex", "google meet", "meet -")  # dort meint "Mikrofon aus" das der Besprechung


def _ist_frage(text: str) -> bool:
    return text.rstrip(" \"»”)").endswith("?")


class Alltag:
    def __init__(self, d):
        self.d = d
        self.vorgemerkt: list[tuple[float, str, bool, bool, bool]] = []  # (wann, Satz, mit Taste, erst nach einem Stopp gesagt, bejaht)
        self.angebot: tuple[float, str, str, str] | None = None  # (wann, was er dann tut, der Satz, wie er ihn gehört hat, nur_mit_taste() davon)
        self.frage_bis = 0.0
        self.nachgeholt = False  # der laufende Auftrag war vorgemerkt: nie ein Countdown
        self.letzte_art, self.seit = "fertig", time.monotonic()
        self._frage_kommt = self._holt_nach = self._nur_ja = False  # _nur_ja: Er wartet auf ein Ja oder Nein, sonst auf nichts
        self._gestoert = False  # seit dieser Frage fiel schon ein anderer Satz: Im Zimmer wird geredet, oder ein Video läuft
        self._woertlich = ("", -1e9)  # dieser Satz war kein verhörter Befehl, sagt er ihn gleich nochmals
        self.bejaht = False  # der Satz, der gerade nochmals durchkommt, bekam ein gesprochenes Ja: Er darf umstellen, hat aber nie die Rechte der Taste
        self.spielt_nach = False  # ein Satz, der schon ihm galt, kommt nochmals durch: nie an einen Claude-Chat, der gerade zuhört
        self._stopps_davor: int | None = None  # solange etwas Vorgemerktes anläuft: der Stand der Notstopps davor
        self._faden: threading.Thread | None = None
        self._dazu: list[str] = []  # was er während des laufenden Auftrags sagte und Claude noch nicht weiss
        self._eile = False  # "Schneller!", und Claude weiss es noch nicht
        self._gruendlich = False  # "Denk mehr nach" mitten im Auftrag, und Claude weiss es noch nicht
        self._bleib = False  # "Bleib dran", und Claude weiss es noch nicht
        self._nebenbei = False  # er stellte eben eine Frage, während er weiterarbeitet (nebenbei): Der nächste Satz ist wohl die Antwort
        self._sperre, self._ersatz = threading.Lock(), threading.Lock()  # _ersatz: nur wo das Hauptprogramm keine eigene hat (Tests)

    # -- ein Satz ------------------------------------------------------------------------------------------------------
    def nimmt(self, b: Befehl, text: str, mit_taste: bool, direkt: bool) -> bool:
        """Vom Hauptprogramm, vor allem anderen: True, wenn der Satz hier erledigt ist."""
        if stimmen.fuer(self.d).nimmt(text, mit_taste):  # "Die zweite", nachdem er andere Stimmen vorgespielt hat
            return True
        d, offen, gefragt = self.d, self.erwartet_antwort(), time.monotonic() < self.frage_bis
        wartet = offen or gefragt or self._frage_kommt  # auch, solange seine Frage noch zu hören ist
        angebot, self.angebot, bis, self.frage_bis, self._frage_kommt = self.angebot, None, self.frage_bis, 0.0, False
        nur_ja, self._nur_ja, gestoert, self._gestoert = self._nur_ja and gefragt, False, self._gestoert, False
        antwort, self._nebenbei = self._nebenbei and gefragt, False
        namentlich = mit_taste or getattr(d, "_mit_weckwort", False)  # sicher ihm gesagt; sonst hört er nur mit, weil er eben etwas fragte
        if b.art in ("stopp", "tafel", "raum", "farbe") or d.kopiert_nebenbei(b):
            return False
        if angebot is not None and time.monotonic() - angebot[0] < ANGEBOT_S and (hoert := getattr(angebot[1], "hoert", None)) and hoert(b, text, mit_taste):  # eine Antwort, die weder Ja noch Nein ist (ohnemodi.Danach)
            return True
        if angebot is not None and angebot[1] == "weiter" and d.werkzeuge.erklaert and re.fullmatch(r"(?:\w+ ){0,3}(?:weiter|go on|continue)(?: \w+){0,2}", norm(text)):  # "Ja, mach weiter" auf "Weiter?"
            d.werkzeuge.geh_weiter()
            return True
        if self._ja_zu(angebot, text):
            klar = namentlich or ja_ohne_taste(text, gestoert)
            if klar and (mit_taste or direkt and angebot[3] != "immer"):  # direkt: Im Modus "immer" gilt sonst auch später noch jedes "Ja" aus dem Zimmer
                self._woertlich = ("", -1e9)  # er war doch gemeint: Beim nächsten Mal gilt er wieder als verhört
                self._gilt(angebot[1], mit_taste, not mit_taste and angebot[3] == "einstellung")
                return True
            self.angebot = angebot
            if klar:
                d.antwort(T("angebot.halten"))
                return True
            if nur_ja:
                self._wartet_weiter(angebot, bis, gestoert)
            if direkt:
                d.blase(T("angebot.mit_namen", weck=d.weckname()))
            d.protokoll.schreibe("ignoriert", grund="kein deutliches Ja, ohne Taste und Weckwort")
            return True
        if self._nein_zu(angebot, text, nur_ja and not gestoert and not namentlich, mit_taste, direkt, gestoert and not namentlich):
            return True
        if nur_ja and not namentlich and not d.immer():
            if angebot is not None and angebot[2] and norm(text) == norm(angebot[2]):  # er sagt seinen Satz nochmals: Er meinte ihn wörtlich
                self._gilt(angebot[2], False)
                return True
            if b.art in ("lassen", "still"):  # nur die Frage ist vom Tisch, nicht was sonst noch läuft
                return self._eigen(b)
            if b.art != "schlaf" or gestoert:
                self._wartet_weiter(angebot, bis, True)  # Gespräch im Zimmer: Er wartet weiter auf sein Ja
                d.protokoll.schreibe("ignoriert", grund="weder Ja noch Nein auf seine Frage")
                return True
        rest = ohne_weckwort(text, d.k["ohr"]["weckwoerter"]) or text
        if b.art == "frei" and direkt and soll_warten(rest):
            return self._warte_mal(angebot, nur_ja, gestoert, wartet)
        if b.art == "frei" and not wartet and (nur_gehoert(rest) and not self._fragte_claude() or d.beschaeftigt() and direkt and (ja_zum_angebot(rest) if self._erklaert() else norm(rest) in NUR_JA)):  # "Okay", "Aha": kein Auftrag. Vorher ging dafür die Tafel weg, und Claude suchte, was zu tun sei
            if direkt and d.beschaeftigt():
                d.werkzeuge.geh_weiter()  # in einer Erklärung geht es weiter
            if direkt and not d.redet_nur():  # sonst steht in der Blase, was er gerade sagt
                d.blase(T("blase.okay"))
            d.protokoll.schreibe("ignoriert", grund="nur zur Kenntnis genommen")
            return True
        if d.beschaeftigt():
            return self._waehrend(b, text, mit_taste, direkt, antwort)
        self._dazu, self._eile, self._gruendlich, self._bleib = [], False, False, False
        if b.art == "frei" and namentlich and time.monotonic() - self.seit < 180 and zuruf(ohne_weckwort(text, d.k["ohr"]["weckwoerter"]) or text) == "eile":  # gleich nach einem Auftrag, der ihm zu lange dauerte
            d.beeil_dich()
            d.antwort(T("eile.ab_jetzt"))
            return True
        self.nachgeholt, self.letzte_art, self.seit = self._holt_nach, "fertig", time.monotonic()
        if b.art == "weiter":
            return self._weiter(text, mit_taste)
        if b.art == "frei" and direkt and not (offen or gefragt) and self._verhoert(text, mit_taste):
            return True
        if (direkt or offen or b.art not in EIGENE) and self._doch_fuer_claude(b, text):  # "Doch nicht" aus einem Video macht nichts rückgängig
            d.auftrag(text)
            return True
        if b.art == "bleib":
            return self._bleib_dran(b, mit_taste, namentlich or gefragt)
        if b.art in EIGENE and not (direkt or offen):  # im Modus "immer" sagt auch ein Video "Danke" oder "Vergiss es"
            d.protokoll.schreibe("ignoriert", grund=f"{b.art}, nicht an ihn gerichtet")
            return True
        if not mit_taste and self.gesperrt(b):
            return self._ohne_taste(b, text, not gefragt)  # wartet Claude auf eine Antwort, gehört das nächste "Ja" ihr
        if b.art in EIGENE:
            return self._eigen(b)
        return False

    def _erklaert(self) -> bool:
        """Ist er gerade mitten in einer Erklärung an der Tafel?"""
        return bool(getattr(getattr(self.d, "werkzeuge", None), "erklaert", False))

    def _fragte_claude(self) -> bool:
        """Endete seine letzte Antwort mit einer Frage? Dann ist auch "Okay" oder "Gut" noch eine Antwort darauf."""
        verlauf = getattr(getattr(self.d, "hirn", None), "verlauf", None)
        return bool(verlauf) and time.monotonic() - verlauf[-1][0] < FRISCH_S and _ist_frage(str(verlauf[-1][2]))

    def beantwortet(self, text: str) -> bool:
        """"Ja", "Die zweite": Ist dieser kurze Satz wohl die Antwort auf Claudes letzte Frage? Dann bleibt, was er dazu gezeichnet hat."""
        return self._fragte_claude() and len(text.split()) <= 5

    def _warte_mal(self, angebot, nur_ja: bool, gestoert: bool, offen: bool) -> bool:
        """"Warte mal": Auf seine Frage hin wartet er länger, mitten in einer Erklärung bleibt er stehen, bis es mit "Weiter" weitergeht, und arbeitet er, hält er an."""
        d, w = self.d, self.d.werkzeuge
        if d.beschaeftigt() and self._erklaert():
            w.verweile()
            w.dazwischen.clear()
        elif d.beschaeftigt():
            d.notstopp()
        elif offen:
            if angebot is not None:
                angebot = (time.monotonic(), *angebot[1:])
            self._wartet_weiter(angebot, time.monotonic() + WARTET_S, gestoert)
            self._nur_ja = nur_ja
            d.blase(T("karte.ich_warte"))
        else:
            d.blase(T("blase.okay"))
        return True

    def _wartet_weiter(self, angebot, bis: float, gestoert: bool) -> None:
        self.angebot, self._nur_ja, self._gestoert, self.frage_bis, self.d._wach_bis = angebot, True, gestoert, bis, bis
        self.d.figur.wach(max(bis - time.monotonic(), 0.0))  # man sieht, dass er weiter zuhört

    def _nein_zu(self, angebot, text: str, auch_ohne_nein: bool, mit_taste: bool, direkt: bool, nur_nein: bool) -> bool:
        """"Nein", "Nein, ich meinte Seite 14" und, gleich nach der Frage, auch "Ich meinte Seite 14". True: erledigt. nur_nein: Es wird im Zimmer
        geredet, dann macht er aus "Nein, ich meinte ..." keinen Auftrag."""
        d = self.d
        if angebot is None or time.monotonic() - angebot[0] >= ANGEBOT_S:
            return False
        nein = nein_zum_angebot(text)
        if nein is None and not angebot[2] and lieber_nicht(ohne_weckwort(text, d.k["ohr"]["weckwoerter"]) or text):
            nein = ""
        if nein is None and auch_ohne_nein and (m := ICH_MEINTE.match(text)):
            nein = m[1].strip()
        if nein is None or nein and nur_nein:
            return False
        if not (mit_taste or direkt):  # Modus "immer", die Frage ist länger her: ein Satz wie jeder andere, und ein blosses "Nein" beendet nur das Angebot
            return not nein
        if not (nein or angebot[2]):
            d.antwort(T("angebot.gut"))
            return True
        if not nein:  # er meinte seinen Satz wörtlich: nicht nochmals fragen
            self._woertlich = (norm(angebot[2]), time.monotonic())
        self._gilt(nein or angebot[2], mit_taste)  # der gewöhnliche Weg: Läuft inzwischen etwas, wird er vorgemerkt
        return True

    def gesperrt(self, b: Befehl) -> bool:
        """Braucht dieser Befehl die Taste? Umstellen darf er auch, was eben ein gesprochenes Ja bekam."""
        stufe = self._stufe(b)
        return bool(stufe) and not (self.bejaht and stufe == "einstellung")

    def _nochmals(self, text: str, mit_taste: bool, bejaht: bool = False) -> None:
        self.spielt_nach, self.bejaht = True, bejaht
        try:
            self.d._satz(text, mit_taste)
        finally:
            self.spielt_nach = self.bejaht = False

    def _verhoert(self, text: str, mit_taste: bool) -> bool:
        """"Voice of" klingt wie "Voice off": harmlos und eindeutig gleich tun, sonst nachfragen. Sagt er denselben Satz gleich nochmals, meint
        er ihn wörtlich, und Claude bekommt ihn. Nur "Tafel kleiner" und "Denk mehr nach" sagt man auch zweimal, weil man es zweimal will."""
        d, rest = self.d, ohne_weckwort(text, self.d.k["ohr"]["weckwoerter"]) or text
        davor, wann = self._woertlich
        treffer = None if norm(rest) == davor and time.monotonic() - wann < ANGEBOT_S else meinte(rest)
        self._woertlich = ("", -1e9)
        if treffer is None:
            return False
        satz, sofort = treffer
        if not (sofort and mit_taste and verstehe(satz).art in ("tafel", "denken")):
            self._woertlich = (norm(rest), time.monotonic())
        d.protokoll.schreibe("verhoert", befehl=satz, sofort=sofort and mit_taste)
        if sofort and mit_taste:
            self._nochmals(satz, True)
        else:
            self._biete(satz, T("angebot.meinten", satz=satz), rest)
        return True

    @staticmethod
    def _ja_zu(angebot, text: str) -> bool:
        return angebot is not None and time.monotonic() - angebot[0] < ANGEBOT_S and ja_zum_angebot(text)

    def meint_angebot(self, text: str) -> bool:
        """Ein "ja" oder "nein" zu dem, was er gerade angeboten hat, und die Antwort auf seine Rückfrage gehören ihm, auch wenn ein Claude-Chat zuhört."""
        offen = self.angebot is not None and time.monotonic() - self.angebot[0] < ANGEBOT_S
        return self.spielt_nach or time.monotonic() < self.frage_bis or offen and (ja_zum_angebot(text) or nein_zum_angebot(text) is not None)

    def _doch_fuer_claude(self, b: Befehl, text: str) -> bool:
        """"Zeig meine Notizen" ohne Merkzettel meint wohl OneNote, "Mikrofon aus" in einer Zoom-Vorlesung das von Zoom, "Egal" nach "Analysis oder
        Physik?" ist eine Antwort."""
        if self.d.ohnemodi.doch_fuer_claude(b):
            return True
        if b.art == "lassen" and lieber_nicht(text):  # "Doch nicht", und es läuft nichts: Es gilt dem, was er eben getan hat
            return True
        if b.art == "lassen" and "egal" in text.lower():
            verlauf = getattr(getattr(self.d, "hirn", None), "verlauf", None)
            return bool(verlauf) and time.monotonic() - verlauf[-1][0] < 120 and _ist_frage(verlauf[-1][2])
        if b.art == "langsam" and not re.search(r"\b(?:du|dir|you|morph|morph)\b", text, re.I):  # "Warum dauert das so lange?", und er hat länger nichts getan: Gemeint ist etwas am Bildschirm
            z = tempo.letzter(self.d.protokoll.zeilen)[0]
            return z is None or tempo.alter_s(z) > 300
        if b.art == "dran" and re.search(r"\b(?:lange?|longer)\b", text, re.I):  # "Dauert das noch lange?", und er tut gerade nichts: ein Download, eine Installation
            return True
        if b.art == "zettel" and b.teile[0] == "an" and "notiz" in text.lower():
            return not getattr(getattr(self.d, "zettel", None), "zettel", True)
        return b.art == "schlaf" and re.search(r"mi[ck]ro", text, re.I) is not None and any(self.d.haende.finde_fenster(n) for n in BESPRECHUNG)

    def _weiter(self, text: str, mit_taste: bool) -> bool:
        """"Mach weiter" weckt ihn, wenn er schläft; sonst geht es mit dem letzten Auftrag weiter, statt nur "Wieder da" zu sagen."""
        d = self.d
        verlauf = getattr(getattr(d, "hirn", None), "verlauf", None)
        if d.figur.schlaeft or not verlauf or time.monotonic() - verlauf[-1][0] > FRISCH_S:
            return False
        if d.lang.blieb_liegen():  # er wurde nicht fertig: dort weiter, mit seinem Plan
            return self._bleib_dran(Befehl("bleib", text), mit_taste, mit_taste or getattr(d, "_mit_weckwort", False))
        d.auftrag(text)
        return True

    def _bleib_dran(self, b: Befehl, mit_taste: bool, gemeint: bool) -> bool:
        """"Bleib dran, bis alles fertig ist", und gerade läuft nichts: Der letzte Auftrag geht weiter, wo er aufhörte. Ohne Taste mit Weckwort, und jede Karte wartet
        dann. Gibt es keinen, ist es mit der Taste ein Auftrag wie jeder andere ("Bleib dran, bis du die Rechnung hast")."""
        d = self.d
        if not gemeint:  # "Bleiben Sie dran" sagt auch jeder Fernsehsender
            d.protokoll.schreibe("ignoriert", grund="Bleib dran, nicht an ihn gerichtet")
            return True
        if d.lang.letzter() is None or d.weg == "lokal":
            if b.teile and mit_taste:
                d.auftrag(b.text)
                return True
            d.antwort(T("dauer.lokal" if d.weg == "lokal" else "lang.woran"))
            return True
        d.auftrag(b.text, b)
        return True

    def _ohne_taste(self, b: Befehl, text: str, anbieten: bool = True) -> bool:
        """Umstellen und Schliessen nur mit gehaltener Sprechtaste, getippt oder im Menü, nie über das Weckwort allein (das kann auch ein
        Video sagen). Nie an Claude weiterreichen, der würde es sonst selbst versuchen. Danach genügt ein "ja", je nach Stufe mit Taste."""
        d = self.d
        d.protokoll.schreibe("ignoriert", grund=f"{b.art} ohne Taste")
        satz = {"zahlwoerter": "zahlwoerter.nur_taste", "schliessen": "nur_taste.schliessen", "dauer": "nur_taste.dauer", "persistent": "nur_taste.persistent", "chat": "nur_taste.chat"}.get(b.art, "nur_taste.einstellung")
        if not anbieten:
            d.antwort(T(satz, weck=d.weckname()))
        elif self._stufe(b) == "immer":
            self.angebot, d._sprache_zuletzt = (time.monotonic(), text, "", "immer"), texte.sprache()
            d.antwort(f"{T(satz, weck=d.weckname())} {T('angebot.taste')}")
        else:  # nur umstellen: Nachfragen genügt, ein deutliches Ja gleich darauf sagt kaum ein Video
            self._biete(text, T("angebot.umstellen", satz=text[:80]), stufe=self._stufe(b))
        return True

    def _stufe(self, b: Befehl) -> str:
        if b.art == "ordner" and b.teile[:1] == ("an",) and b.teile[1] and self.d.ohnemodi.unterlagen.kennt(b.teile[1]):  # diesen Ordner hat er schon einmal mit der Taste freigegeben
            return ""
        return nur_mit_taste(b, konfigmodul.einstellungen_nur_mit_taste(self.d.k))

    def _biete(self, satz: str, frage: str, gehoert: str = "", stufe: str | None = None) -> None:
        """Fragt, ob er `satz` tun soll, und hört danach kurz zu: Ein gesprochenes "Ja, genau" genügt, ohne Taste und ohne Weckwort. Nur was ihm
        mehr erlaubt als bisher (immer zuhören, Persistent-Modus, bezahlte API), braucht auch dann die Sprechtaste; dafür geht auch kein Ohr auf."""
        stufe = self._stufe(verstehe(satz, weckwoerter=self.d.k["ohr"]["weckwoerter"])) if stufe is None else stufe
        self.angebot, self.d._sprache_zuletzt = (time.monotonic(), satz, gehoert, stufe), texte.sprache()  # sein "Ja" darauf bleibt in dieser Sprache
        self.d.antwort(frage + (f" {T('angebot.halten')}" if stufe == "immer" else ""))
        self._frage_kommt = self._nur_ja = stufe != "immer"
        self._gestoert = False
        if getattr(self.d.mund, "stumm", False) or not getattr(self.d.mund, "an", True):
            self.stimme_fertig()

    def _gilt(self, satz: str, mit_taste: bool, bejaht: bool = False) -> None:
        """Den Satz ausführen, als hätte er ihn eben gesagt: ohne Taste mit Weckwort davor, dann gelten auch dessen Grenzen. Wird daraus ein Auftrag an
        Claude ("Schliess Word", und Word ist nicht offen), wartet jede Karte auf ihr eigenes Ja, statt herunterzuzählen."""
        if (tu := getattr(satz, "tu", None)) is not None:
            tu(mit_taste)
            return
        self._nochmals(satz if mit_taste else f"{self.d.weckname()}, {satz}", mit_taste, bejaht)

    # -- während ein Auftrag läuft -------------------------------------------------------------------------------------
    def _waehrend(self, b: Befehl, text: str, mit_taste: bool, direkt: bool, antwort: bool = False) -> bool:
        """antwort: Er hat eben etwas gefragt, während er weiterarbeitet. "Egal" und "Nein, lieber Business" halten dann nichts an, sie sind die Antwort."""
        d = self.d
        if b.art == "leer":
            return True
        if not direkt:  # Modus "immer": vielleicht ein Video. Nur die Blase, und sie sagt, wie es doch geht
            d.protokoll.schreibe("ignoriert", grund="Auftrag läuft noch")
            d.buehne.sende({"art": "sage", "text": T("blase.noch_dran_weck", weck=d.weckname())})
            return True
        if antwort and b.art in ("frei", "lassen", "zettel"):
            return self._dazu_sagen(text, mit_taste)
        if b.art == "bleib":
            if not (mit_taste or getattr(d, "_mit_weckwort", False)):
                return self._waehrend(b, text, False, False)
            self._bleib = True
            d.lang.bleib()
            d.werkzeuge.dazwischen.clear()
            d.buehne.sende({"art": "sage", "text": T("blase.bleib")})
            return True
        if b.art == "lassen":  # "Abbrechen", "Vergiss es": der laufende Auftrag ist gemeint
            d.notstopp()
            return True
        if (b.art in SOFORT or (b.art, *b.teile[:1]) in SOFORT_AUCH) and (mit_taste or not self.gesperrt(b)) and not d.ohnemodi.doch_fuer_claude(b):
            d.werkzeuge.dazwischen.clear()  # kurz beantwortet, die Erklärung geht weiter
            if b.art == "videomodus":
                d.videomodus_jetzt(b.teile[0] == "an")
                return True
            if b.art == "chat":
                d.chat.befehl(b)
                return True
            if b.art == "denken":
                return self._denken_mittendrin(b)
            if b.art in ("wischen", "still") and self._erklaert():  # er will die Erklärung nicht mehr: Sonst redete er beim nächsten Schritt einfach weiter
                d.leise_halt()
            return self._eigen(b) if b.art in EIGENE else d.fest(b)
        if b.art == "weiter":  # er ist ja dran
            if not d.werkzeuge.geh_weiter() and not self._erklaert():  # mitten in einer Erklärung unterbrochen: Sie geht mit diesem Satz weiter
                d.buehne.sende({"art": "sage", "text": T("blase.noch_dran")})
            return True
        rest = ohne_weckwort(text, d.k["ohr"]["weckwoerter"]) or text
        if b.art == "frei" and self._erklaert() and (tempo_wort := bewegung.satz_dazu(rest)) and tempo_wort[0] == "bloss":  # "Nicht so schnell": Er redet gerade, also gilt es der Stimme. Läuft das Modell, kam der Satz nicht bis hierher
            d.werkzeuge.dazwischen.clear()
            stimmen.fuer(d).tempo(tempo_wort[2])
            return True
        wie = ""
        if b.art == "frei" and (mit_taste or getattr(d, "_mit_weckwort", False)):  # ihm gesagt, nicht nur im Zimmer
            if not d.ohnemodi.wechselt(rest):
                wie = zuruf(rest)
            elif not mit_taste:  # jetzt, nicht erst mit dem nächsten Ergebnis: Beim nächsten `fuehre` klickt das Programm gleich selbst (fuehrung.uebernimm)
                self._ohne_rechte()
        if wie == "eile":  # gilt diesem Auftrag, nicht einem danach
            self._eile = True
            d.beeil_dich()
            d.werkzeuge.dazwischen.clear()
            d.buehne.sende({"art": "sage", "text": T("blase.eile")})
            return True
        if korrektur := wie == "anders":  # "Nein, ich meinte die andere": der laufende ist falsch, nicht erst zu Ende bringen
            d.notstopp()
        redet = d.redet_nur() or d.unterbrach()
        if redet:  # er erklärt nur: Dieser Satz geht vor, und ohne "Das mache ich danach"
            d.leise_halt()
        if not self.vormerken(text, mit_taste, self.bejaht, vorn=redet or bool(korrektur)):
            return False
        if redet or korrektur:  # kommt gleich dran, nicht erst danach
            return True
        if dazu := b.art == "frei" and (mit_taste or getattr(d, "_mit_weckwort", False)):  # vielleicht gilt es dem, woran er gerade arbeitet: Claude erfährt es sofort
            with self._sperre:
                self._dazu.append(text)
        d.buehne.sende({"art": "sage", "text": T("blase.zuruf" if dazu else "blase.vorgemerkt", satz=rest[:80])})  # nur zeigen: Eine Ansage störte jedes Mal
        return True

    def _denken_mittendrin(self, b: Befehl) -> bool:
        """"Denk mehr nach", während er arbeitet: Claude Code stellt die Stufe mitten im Auftrag nicht um (abo.py), also erfährt Claude es in Worten,
        und für alles, was daran anschliesst, gilt die Stufe wirklich. Weniger heisst: abkürzen."""
        d, jetzt = self.d, self.d.denkwahl().stufe
        d.fest(b)
        neu = d.denktiefe.gilt() or d.k["gehirn"]["gruendlichkeit"]
        if tempo.rang(neu) < tempo.rang(jetzt):
            self._eile = True
            d.beeil_dich()
        self._gruendlich = tempo.rang(neu) > tempo.rang(jetzt)
        return True

    def _dazu_sagen(self, text: str, mit_taste: bool) -> bool:
        """Die Antwort auf eine Frage nebenbei: Claude bekommt sie mit dem nächsten Ergebnis eines Werkzeugs."""
        if not self.vormerken(text, mit_taste):
            return False
        with self._sperre:
            self._dazu.append(text)
        self.d.buehne.sende({"art": "sage", "text": T("blase.zuruf", satz=(ohne_weckwort(text, self.d.k["ohr"]["weckwoerter"]) or text)[:80])})
        return True

    def nebenbei(self, frage: str) -> None:
        """Eine Frage, die nichts aufhält: Er stellt sie, hört kurz ohne Weckwort zu und arbeitet währenddessen weiter. Ohne Antwort gilt seine Vorauswahl."""
        self.angebot = None  # ein "Ja" gilt jetzt dieser Frage
        self._nebenbei = self._frage_kommt = True
        self._nur_ja = self._gestoert = False
        if frage:
            self.d._sprich(frage)
        if not frage or getattr(self.d.mund, "stumm", False) or not getattr(self.d.mund, "an", True):
            self.stimme_fertig()

    def zurufe(self) -> list[str]:
        """Für Claude, mit dem nächsten Ergebnis eines Werkzeugs: was der Nutzer während dieses Auftrags dazu sagte. Was hier mitgeht, kommt danach nicht
        nochmals. Lief kein Werkzeug mehr, bleibt es vorgemerkt und ist gleich danach dran."""
        d, w = self.d, self.d.werkzeuge
        if not (self._dazu or self._eile or self._gruendlich or self._bleib) or d.stopp.is_set() or d.weg == "lokal" or w.plan is not None or w.darf_ablauf or w.erlaubnis is not None or getattr(d.chat, "vom_chat", False):
            return []
        with self._sperre:
            dazu, self._dazu, eile, self._eile, gruendlich, self._gruendlich, bleib, self._bleib = self._dazu, [], self._eile, False, self._gruendlich, False, self._bleib, False
            mit = [v for v in self.vorgemerkt if v[1] in dazu and not v[3]]
            self.vorgemerkt = [v for v in self.vorgemerkt if v not in mit]
        if mit:
            self._ohne_rechte()  # wie bei allem, was er während der Arbeit sagt: Karten warten auf sein Ja, statt herunterzuzählen
        w.gesagt.extend(v[1] for v in mit)
        if mit or eile or bleib:
            d.protokoll.schreibe("zuruf", saetze=len(mit), eile=eile, **({"bleib": True} if bleib else {}))
        weck = d.k["ohr"]["weckwoerter"]
        return [f"Der Nutzer sagt gerade: «{ohne_weckwort(v[1], weck) or v[1]}». Gilt es diesem Auftrag, ändern Sie sofort, was Sie tun. Ist es etwas Neues, erledigen Sie es gleich danach. Nicht nachfragen, ob es gilt." + (" " + tempo.sorgfalt_text() if tempo.will_sorgfalt(v[1]) else "")
                for v in mit] + (["Der Nutzer will, dass es schneller geht: ab jetzt der kürzeste Weg, ohne langes Nachdenken und ohne Zwischensätze."] if eile else
                               [f"Der Nutzer will, dass Sie für diesen Auftrag gründlicher nachdenken. {tempo.sorgfalt_text()}"] if gruendlich else []) + (
                    ["Der Nutzer will, dass Sie an diesem Auftrag dranbleiben, bis alles getan ist: Melden Sie mit `stand`, was noch offen ist. Klappt ein Weg nicht, nehmen Sie einen anderen. Mehr erlaubt ist "
                     "deswegen nichts."] if bleib else [])

    def _ohne_rechte(self) -> None:
        """Der laufende Auftrag verliert die Rechte der Taste. Der Persistent-Modus geht deswegen nicht aus."""
        d = self.d
        d._bleibt_dran = d._bleibt_dran or d._grenzenlos()
        d._auftrag_mit_taste = False

    def zuruf_wartet(self) -> bool:
        """Sagte er eben etwas zum laufenden Auftrag, das Claude noch nicht weiss? Dann hält eine Folge vor dem nächsten Schritt an (folge.py)."""
        return bool(self._dazu)

    def frage_weiter(self) -> None:
        """Die Erklärung wartet, weil er etwas ausprobierte, und nun ist es still: einmal leise fragen, und auf "Ja" oder "Weiter" hören."""
        self.angebot = (time.monotonic(), "weiter", "", "")
        self._frage_kommt, self._nur_ja, self._gestoert = True, False, False
        self.d._sprich(T("frage.weiter"))
        if getattr(self.d.mund, "stumm", False) or not getattr(self.d.mund, "an", True):
            self.stimme_fertig()

    def vormerken(self, text: str, mit_taste: bool, bejaht: bool = False, erst_fragen: bool = False, vorn: bool = False) -> bool:
        """bejaht: Dieser Satz bekam eben ein gesprochenes Ja. Nie aus self.bejaht gelesen, denn auch Helfer und Chats rufen das aus eigenen Fäden.
        erst_fragen: Es ist nicht sicher, dass er Morph galt; wie nach langer Zeit fragt er zuerst. vorn: Dafür hielt er eben an, also vor allem anderen."""
        if len(self.vorgemerkt) >= VORGEMERKT_MAX and not vorn:
            return False
        self.d.protokoll.schreibe("vorgemerkt", taste=mit_taste, laenge=len(text))
        with self._sperre:  # der Faden endet nur unter derselben Sperre: So bleibt nie ein Satz liegen
            if self.d.zurueckgenommen():  # die Stopptaste, während dieser Satz verteilt wurde: gestoppt() räumt vielleicht gerade auf, dann käme er danach in die Liste
                return True
            self.vorgemerkt.insert(0 if vorn else len(self.vorgemerkt), (-1e9 if erst_fragen else time.monotonic(), text, mit_taste, self.d.stopp.is_set(), bejaht))
            if self._faden is None:
                self._faden = threading.Thread(target=self._nachholen, daemon=True)
                self._faden.start()
        return True

    def stopp_und(self, text: str, mit_taste: bool, eigen: bool) -> bool:
        """"Stopp, nimm die andere Vorlesung": sofort anhalten, wie bei "Stopp" allein, und danach den ganzen Satz als neuen Auftrag."""
        d = self.d
        rest = ohne_weckwort(text, d.k["ohr"]["weckwoerter"])
        if eigen or not (d.beschaeftigt() or d.freigabe.offen) or not stopp_am_anfang(rest if rest is not None else text):
            return False
        if not d.stopp.is_set():  # vielleicht hielt schon das Mitgeschriebene an
            d.notstopp()
        satz = rest if rest is not None else text
        if (mit_taste or rest is not None) and len(norm(satz).split()) >= 3:
            self.vormerken(satz, mit_taste)
        return True

    def gestoppt(self) -> None:
        """Notstopp: Der Nutzer will Ruhe, also auch nichts mehr danach, und kein Satz aus dem Zimmer gilt mehr als Antwort."""
        with self._sperre:
            self.vorgemerkt, self._dazu, self._eile, self._gruendlich, self._bleib = [], [], False, False, False
        self.angebot, self._frage_kommt, self._nebenbei, self.frage_bis = None, False, False, 0.0
        self.d._wach_bis = 0

    def ueberholt(self) -> bool:
        """Kam ein Notstopp, während etwas Vorgemerktes gerade anlief? Dann beginnt es nicht mehr (auftrag löscht den Stopp sonst)."""
        return self._stopps_davor is not None and self._stopps_davor != getattr(self.d, "_stopps", 0)

    def _nachholen(self) -> None:
        """Wartet, bis der laufende Auftrag zu Ende ist, dann eins nach dem anderen."""
        d = self.d
        while True:
            with self._sperre:
                if not self.vorgemerkt:
                    self._faden = None
                    return
            arbeit = getattr(d, "arbeit", None)
            if arbeit is not None and arbeit.is_alive():
                arbeit.join()
                continue
            with getattr(d, "_satz_sperre", None) or self._ersatz:
                if d.beschaeftigt():  # der Nutzer war schneller: danach
                    continue
                if not getattr(getattr(d, "freigabe", None), "offen", False):
                    self._naechster()
                    continue
            time.sleep(0.05)  # die Karte eines Chats ist offen: Was vorher gesagt war, ist nie eine Antwort darauf

    def _naechster(self) -> None:
        d, self._stopps_davor = self.d, getattr(self.d, "_stopps", 0)
        try:
            with self._sperre:  # ein Helfer oder ein Chat merkt vielleicht genau jetzt etwas vor: Das darf hier nicht verloren gehen
                if not self.vorgemerkt:  # Notstopp in genau diesem Augenblick: nichts mehr da
                    return
                wann, text, mit_taste, danach, bejaht = self.vorgemerkt.pop(0)
                alt = time.monotonic() - wann > ALT_S and not (self.letzte_art == "gestoppt" and not danach)
                if alt and wann > 0:  # wirklich lange her, dann auch alles danach
                    self.vorgemerkt = []
            if self.letzte_art == "gestoppt" and not danach:  # er nahm die Maus: dann nichts von selbst weiter
                d.blase(T("vorgemerkt.weg", satz=text[:80]))
            elif alt:  # er ist vielleicht gar nicht mehr da: Hier genügt kein "Ja" aus dem Zimmer
                self._biete(text, T("vorgemerkt.alt", satz=ohne_weckworte(text[:120], d.k["ohr"]["weckwoerter"])), stufe="immer")  # das Mikrofon hört mit
            else:
                self._ausfuehren(text, mit_taste, time.monotonic() - wann > EBEN_S, bejaht)
        except Exception as e:  # nie den Faden still sterben lassen
            d.protokoll.schreibe("fehler_satz", grund=repr(e)[:300])
        finally:
            if self.ueberholt():
                d.stopp.set()  # der Notstopp kam, als der Auftrag schon anlief
                self.angebot, self._frage_kommt, self.frage_bis = None, False, 0.0  # auch was er dabei noch fragte
                d.mund.still()
            self._stopps_davor = None

    def _ausfuehren(self, text: str, mit_taste: bool, lange_her: bool, bejaht: bool = False) -> None:
        """Wie eben gesagt, aber ohne so zu tun, als wäre der Nutzer gerade da (_zuletzt_da)."""
        d, da = self.d, getattr(self.d, "_zuletzt_da", -1e9)
        d._satzende_jetzt = d._satz_nr = None
        self._holt_nach = lange_her
        sprache = sprachwahl.fuer_satz(text, getattr(d, "_sprache_zuletzt", None) or texte.grundsprache())  # "Und die zweite" gehört noch zu dem, was eben lief
        try:
            with texte.in_sprache(sprache):
                self._nochmals(text if mit_taste else f"{d.weckname()}, {text}", mit_taste, bejaht)
        finally:
            self._holt_nach, d._zuletzt_da = False, da

    # -- Rückfragen ----------------------------------------------------------------------------------------------------
    def ende(self, art: str, text: str) -> None:
        """Vor dem Schlusssatz eines Auftrags. Endet er mit einer Frage, hört er danach kurz auf die Antwort."""
        self.letzte_art = art
        self._frage_kommt, self._nur_ja = art == "fertig" and _ist_frage(text), False
        if self._frage_kommt and (getattr(self.d.mund, "stumm", False) or not getattr(self.d.mund, "an", True)):
            self.stimme_fertig()

    def stimme_fertig(self) -> None:
        """Die Stimme schweigt: erst jetzt beginnt die Zeit für die Antwort, sonst hörte er sich selbst zu."""
        d = self.d
        if not self._frage_kommt or d.mund.spricht.is_set():
            return
        self._frage_kommt, self.frage_bis = False, time.monotonic() + FRAGE_S
        if getattr(d, "ohr", None) is not None and d._ohr_soll():
            d._wach_bis = self.frage_bis
            d.figur.wach(FRAGE_S)

    def erwartet_antwort(self) -> bool:
        """Dann zählt im Modus "immer" auch ein einzelnes Wort ("Ja", "Analysis")."""
        return time.monotonic() < self.frage_bis or (self.angebot is not None and time.monotonic() - self.angebot[0] < ANGEBOT_S)

    def nutzer_dran(self) -> bool:
        """Spricht der Nutzer gerade, oder wartet Morph auf sein Wort? Dann darf keine Karte eines Chats dazwischenkommen: Sein "Ja, mach" gälte ihr."""
        d = self.d
        erkennt = getattr(getattr(d, "ohr", None), "erkennt_taste", None)
        taste = getattr(d, "sprechtaste", None)
        return self.erwartet_antwort() or self._frage_kommt or bool(callable(taste) and taste()) or bool(erkennt is not None and erkennt.is_set())

    # -- was er selbst beantwortet ---------------------------------------------------------------------------------------
    def _eigen(self, b: Befehl) -> bool:
        d = self.d
        if b.art in ("grund", "hier", "knapp", "eigene"):
            return d.ohnemodi.fest(b)
        if b.art in ("dank", "still", "lassen"):
            if b.art == "still":
                d.mund.still()
            d.blase(T({"dank": "blase.gern", "still": "blase.still", "lassen": "blase.okay"}[b.art]))
            print(T("kon.fest", satz=b.art), flush=True)
        elif b.art == "hilfe":
            self._hilfe(*b.teile)
        elif b.art == "langsam":
            satz, tut = self.langsam()
            self._biete(tut, satz) if tut else d.antwort(satz)
        elif b.art == "stimme" and b.teile[0] not in ("an", "aus"):
            return stimmen.fuer(d).befehl(b)
        elif b.art == "stimme":
            d.antwort(self.stimme(b.teile[0] == "an"))
        elif b.art == "dran":
            d.antwort((d.werkzeuge.gerade.satz() or T("dran.arbeit", s=round(time.monotonic() - self.seit))) if d.beschaeftigt() else
                      T("dran.da" if re.search(r"\b(?:hörst|hear|there|wach|bist\s+du\s+(?:noch\s+)?(?:da|dran))\b", norm(b.text)) else "dran.nichts"))
        else:
            d.antwort(self.stand() if b.art == "stand" else T("version.satz", nr=__version__.split(".")[1]) if b.art == "version" else self.warum())
        return True

    def _hilfe(self, thema: str, wie: str) -> None:
        d = self.d
        if not thema:
            if not d.beschaeftigt():
                self._liste_zeigen()
            d.antwort(T("hilfe.alles"))
            return
        befehl = ANGEBOTE.get(thema, ("", ""))[wie == "aus"]
        if befehl:
            self._biete(befehl, f"{T(f'hilfe.{thema}')} {T('angebot.soll')}")
        else:
            d.antwort(T(f"hilfe.{thema}"))

    def _liste_zeigen(self) -> None:
        w = self.d.werkzeuge
        try:
            if w.abbild is None:
                w.neues_bild()
            w._w_zeichne([{"form": "tafel", "text": T("hilfe.titel")}, {"form": "liste", "art": "punkte", "eintraege": T("hilfe.liste").split("|")}], dauer_s=120)
        except Exception as e:  # nur zum Zeigen, gesagt wird es trotzdem
            self.d.protokoll.schreibe("hilfe_zeigen", grund=repr(e)[:200])

    def stand(self) -> str:
        """"Welches Modell nutzt du?", "Hörst du immer zu?": was gerade gilt."""
        d, g = self.d, self.d.k["gehirn"]
        name = "Opus 5." + m[1] if (m := re.search(r"opus-5-([56])", g["modell"])) else next((n for n in ("opus", "sonnet", "haiku", "fable") if n in g["modell"]), g["modell"]).capitalize()
        hoert = T("stand.hoert_immer") if d.immer() else T("stand.hoert_weck", weck=d.weckname()) if d.k["ohr"]["immer_zuhoeren"] else T("stand.hoert_taste")
        satz = T("stand.satz", modell=name if d.weg != "lokal" else str(g.get("lokal_modell", "Ollama")), weg=T(f"stand.weg.{d.weg}"),
                 stufe=tempo.rang(d.denktiefe.gilt() or g["gruendlichkeit"]) + 1, hoert=hoert)
        ordner = getattr(d, "ordner", None)
        an = [n for n, ist in ((T("persistent.menue"), konfigmodul.persistent(d.k)), (T("app.videomodus_an").rsplit(" ", 1)[0], (d.k.werte.get("buehne") or {}).get("videomodus") is True),
                               (getattr(ordner, "name", ""), ordner is not None and ordner.an_ist)) if ist]
        return satz + (" " + T("stand.an", was=", ".join(an)) if an else "")

    def langsam(self) -> tuple[str, str]:
        """"Warum bist du so langsam?": (der wahre Grund aus den eigenen Messungen, was er auf ein "Ja" tut oder "")."""
        d, wahl = self.d, self.d.denkwahl()
        stand = getattr(d, "abo_stand", None)
        if d.weg == "abo" and isinstance(stand, dict) and stand.get("status") == "rejected":
            from .abo import kontingent_satz
            return kontingent_satz(stand), ""
        if d.weg == "lokal":
            from .abo import finde_claude
            return (f"{T('tempo.lokal')} {T('tempo.lokal.frage')}", "Schalte auf Abo") if finde_claude() else (T("tempo.lokal"), "")
        if d.beschaeftigt():
            s, phase = max(round(time.monotonic() - self.seit), 1), str(getattr(getattr(d, "hirn", None), "phase", "") or "")
            if phase == "ueberlast":
                return T("blase.denkt.ueberlast"), ""
            if tempo.rang(wahl.stufe) > 0:
                return T("tempo.laeuft.stufe", stufe=tempo.rang(wahl.stufe) + 1, s=s), "Schneller"
            if phase.partition(":")[2] in tempo.ZEICHNEND:
                return T("tempo.laeuft.zeichnen", s=s), ""
            n = len(d.werkzeuge.getan)
            return T("tempo.laeuft.schritte", n=n) if n >= 4 else T("tempo.laeuft.denken", s=s), ""
        z, satz, ueblich = tempo.letzter(d.protokoll.zeilen)
        if z is None:
            return T("tempo.nichts"), ""
        knapp = getattr(getattr(getattr(d, "speicher", None), "letzte", None), "ram", "gut") != "gut"
        name, werte = tempo.woran(z, satz, knapp)
        text = T(f"tempo.{name}", **werte)
        if name == "stufe":
            jetzt = d.denktiefe.gilt() or d.k["gehirn"]["gruendlichkeit"]
            return (f"{text} {T('tempo.stufe.frage')}", "Denk wieder normal") if tempo.rang(jetzt) > 0 else (f"{text} {T('tempo.stufe.vorbei')}", "")
        return text + (" " + T("tempo.mittel", m=f"{ueblich:.0f}") if ueblich and name != "normal" else ""), ""

    def warum(self) -> str:
        """"Warum fragst du immer?": der Grund, und was es seltener macht."""
        d = self.d
        mehr = "warum.immer" if d.immer() else "warum.countdown" if "opus" in d.k["gehirn"]["modell"] and d.weg != "lokal" else "warum.modell"
        return f"{T('warum')} {T(mehr)}"

    def stimme(self, an: bool) -> str:
        """"Stimme aus" / "Stimme an", gemerkt in [mund] an. Aus: Was er sagen würde, zeigt die Sprechblase."""
        d = self.d
        d.k["mund"]["an"] = d.mund.an = an
        if an:
            d.mund.stumm = False
        konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "mund", "an", an)
        d.protokoll.schreibe("einstellung", art="stimme", wert=an)
        return T("stimme.an" if an else "stimme.aus")
