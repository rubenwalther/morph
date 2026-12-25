"""Videomodus: Die Bühne (Figur, Zeichnungen, Stoppuhr) ist in Bildschirmaufnahmen wie OBS oder der Xbox Game Bar zu
sehen, aber nie auf den Bildschirmfotos für Claude.

Normal ist das Fenster der Bühne mit SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE = 0x11) von allen Aufnahmen
ausgenommen: Claude sieht sie nicht, OBS und Game Bar aber auch nicht. Im Videomodus steht es auf WDA_NONE (0). Vor jedem
eigenen Bildschirmfoto (Augen: Bild, Bild beim Sprechen, Vergleich, Zoom, Warten auf Ruhe) nimmt sich die Bühne wieder
aus (0x11, dann zwei fertig gezeichnete Frames abwarten, DwmFlush) und bestätigt das mit einer Antwortzeile; erst dann
entsteht das Foto, danach geht sie zurück auf 0. In der Aufnahme blinzelt die Figur dabei kurz (videomodus_blink_ms im
Protokoll). Ohne Bestätigung in FRIST_S: kein Foto, Fehler, Videomodus aus (sicher statt falsch).

Ausgeblendet wird über dieselbe Affinität wie im normalen Modus, nicht über die Deckkraft: Die Bühne ist ein durchsichtiges
Fenster mit eigener Alpha-Ebene, und SetLayeredWindowAttributes darauf kann den Hintergrund deckend machen. So ist das Foto im
Videomodus genau so entstanden wie jedes Foto im normalen Modus. Am PC gelaufen (Protokoll bis 22.12.2026): In 1103 Fotos kam jedes "unsichtbar"
rechtzeitig, meist nach 31 ms, spätestens nach 141 ms. UNGEPRÜFT UNTER WINDOWS ist nur mit_buehne ("Prüf dich", Prüfung kopie).

Ohne Blinzeln (seit 0.9.2, darunter.py, Experiment "versuche.ohne_blinzeln"): Die Bühne bleibt stehen, und was sie verdeckt, kommt aus dem Fenster darunter. Dann gibt
fuer_foto eine Decke, mit der augen.py das Rohbild aufräumt. Der Weg von oben bleibt der Rückfall (blinzeln=True), wenn das nicht geht oder zu viel grau bliebe.

Umgeschaltet wird sofort, auch mitten in einem Auftrag: Läuft gerade ein Foto, wartet das Umschalten, bis es fertig ist (und
umgekehrt), nie beides zugleich. Das Gegenstück zum Ausblenden ist mit_buehne: Für genau ein Foto ist die Bühne sichtbar, damit
Claude seine Zeichnungen ansehen und kopieren kann (Werkzeug ausschnitt).
"""
from __future__ import annotations

import contextlib
import threading
import time

FRIST_S = 0.3  # so lange wartet ein Foto höchstens auf "unsichtbar"
FOTO_FRIST_S = 1.5  # so lange auf "sichtbar": Dafür malt die Seite zuerst einen Grund unter die Zeichnung
ZIEHT_UM = "zieht um"  # so antwortet die Bühne auf "decke", solange sie den Bildschirm wechselt
START_S = 15.0  # so lange darf die Bühne beim Start laden


class BuehneSichtbar(OSError):
    """Die Bühne hat das Ausblenden vor einem Foto nicht bestätigt: kein Foto (OSError: Claude bekommt einen Werkzeugfehler)."""


class KeinErsatz(OSError):
    """Ohne Blinzeln geht dieses Bild nicht (darunter.py): Die Bühne sagt nicht, wo sie malt, oder zu viel bliebe grau. Dann blendet sie sich aus wie bisher."""


class Vorhang:
    """Hauptprogramm-Seite des Videomodus. buehne: frage(befehl, frist) -> Antwort oder None, sende(befehl), lebt().
    weg(grund): wird gerufen, wenn der Videomodus wegen eines Fehlers ausgeht (Hauptprogramm: merken, sagen)."""

    def __init__(self, buehne, protokoll=None, weg=lambda grund: None, uhr=time.monotonic, frist_s: float = FRIST_S):
        self.buehne, self.protokoll, self.weg, self.uhr, self.frist_s = buehne, protokoll, weg, uhr, frist_s
        self.an = False
        self.unsicher = False  # die Bühne kann gerade in Fotos sichtbar sein: Videomodus an oder sein Ende unbestätigt
        self._sperre = threading.RLock()  # ein Foto nach dem anderen, und nie umschalten, solange eines entsteht; im selben Faden verschachtelt nur einmal ausblenden
        self._tiefe = 0
        self._zeigt = False  # gerade entsteht ein Foto MIT Bühne
        self.darunter = None  # ohne Blinzeln: darunter.Darunter, vom Hauptprogramm; None: wie bis 0.9.1
        self._decke = None  # solange so ein Foto entsteht
        self._geschaltet = 0
        self.rand = False  # steht der feine Rand um den Bildschirm (aufnahmerand.py)? Die Bühne sagt es beim Einschalten

    def _schreibe(self, art: str, **felder) -> None:
        if self.protokoll is not None:
            self.protokoll.schreibe(art, **felder)

    @staticmethod
    def _ok(antwort) -> bool:
        return isinstance(antwort, dict) and antwort.get("ok") is True

    def _lebt(self) -> bool:
        lebt = getattr(self.buehne, "lebt", None)
        return bool(lebt()) if lebt is not None else True

    def _zurueck(self) -> bool:
        """Bühne wieder ausnehmen (0x11). Erst mit Bestätigung gilt sie als sicher; ohne Bühne gibt es nichts zu sehen."""
        if not self._lebt():
            self.unsicher = False
            return True
        ok = self._ok(self.buehne.frage({"art": "videomodus", "an": False}, self.frist_s))
        if ok:
            self.unsicher = False
        return ok

    def schalten(self, an: bool) -> bool:
        """Videomodus an oder aus. True, wenn die Bühne es bestätigt hat. Ohne Bestätigung beim Einschalten bleibt er aus. Gilt sofort, auch mitten
        in einem Auftrag: Entsteht gerade ein Foto, ist es zuerst fertig (höchstens Bruchteile einer Sekunde)."""
        with self._sperre:
            self._geschaltet += 1
            if an:
                if not self._lebt():
                    self._schreibe("videomodus", an=False, grund="keine Bühne")
                    return False
                self.unsicher, self.an = True, True  # schon vor der Antwort: ab jetzt jedes Foto nur mit Bestätigung
                antwort = self.buehne.frage({"art": "videomodus", "an": True}, self.frist_s)
                if not self._ok(antwort):
                    self.an = False
                    self._zurueck()
                    self._schreibe("videomodus", an=False, grund=self._grund(antwort))
                    return False
                self.rand = antwort.get("rand") is True
                self._schreibe("videomodus", an=True, rand=self.rand)
                return True
            self.an = False
            ok = self._zurueck()
            self._schreibe("videomodus", an=False, bestaetigt=ok)
            return ok

    def beim_start(self, frist_s: float = START_S) -> bool:
        """Der Videomodus war gemerkt, aber die Bühne lädt noch. Bis sie antwortet, bleibt sie ausgenommen wie sonst auch, und kein Foto wartet auf
        sie. Schaltet der Nutzer in dieser Zeit selbst, gilt das."""
        davor = self._geschaltet
        antwort = self.buehne.frage({"art": "videomodus", "an": False}, frist_s)  # ohne Sperre, und es ändert nichts
        if not self._ok(antwort):
            self._schreibe("videomodus", an=False, grund=self._grund(antwort))
            return False
        with self._sperre:
            return davor == self._geschaltet and self.schalten(True)

    @staticmethod
    def _grund(antwort) -> str:
        return "keine Antwort" if antwort is None else str(antwort.get("grund", "abgelehnt"))[:80]

    @contextlib.contextmanager
    def fuer_foto(self, wofuer: str = "bild", blinzeln: bool = False):
        """Um jedes eigene Bildschirmfoto: im Videomodus vorher ausblenden (mit Bestätigung), danach wieder einblenden. Gibt None: Die Bühne ist nicht darauf. Oder eine Decke
        (darunter.py): Sie ist darauf, und das Rohbild gilt erst, wenn die Decke es aufgeräumt hat. blinzeln: auf jeden Fall ausblenden."""
        with self._sperre:
            if self._zeigt:
                raise BuehneSichtbar("Gerade entsteht ein Bild mit Bühne, darum kein gewöhnliches.")
            if self._decke is not None and not blinzeln:  # verschachtelt: Sie steht noch immer da
                yield self._decke
                return
            if self.darunter is not None and self.an and not blinzeln and not self._tiefe and self._lebt():
                yield from self._mit_decke(wofuer)
                return
            if self._tiefe or not self.unsicher or not self._lebt():
                self._tiefe += 1
                try:
                    yield
                finally:
                    self._tiefe -= 1
                return
            t0 = self.uhr()
            antwort = self.buehne.frage({"art": "verbergen"}, self.frist_s)
            warte_ms = round((self.uhr() - t0) * 1000)
            if not self._ok(antwort):
                grund, war_an = self._grund(antwort), self.an
                self._schreibe("videomodus_fehler", grund=grund, wofuer=wofuer, warte_ms=warte_ms)
                self.an = False
                self._zurueck()
                try:
                    if war_an:  # sonst war nur ein Foto mit Bühne nicht zu Ende bestätigt
                        self.weg(grund)
                except Exception as e:  # das Melden darf den Fehler nie verdecken
                    self._schreibe("videomodus_fehler", grund=f"melden: {e!r}"[:120], wofuer=wofuer)
                raise BuehneSichtbar("Die Bühne hat das Ausblenden nicht bestätigt. Kein Bild gemacht" + (", der Videomodus ist jetzt aus" if war_an else "") +
                                     ". Bitte nochmals versuchen.")
            if not self.an:
                self.unsicher = False  # bestätigt ausgenommen und kein "zeigen" danach: wieder sicher
            self._tiefe += 1
            try:
                yield
            finally:
                self._tiefe -= 1
                if self.an:
                    self.buehne.sende({"art": "zeigen"})
                self._schreibe("videomodus_blink", videomodus_blink_ms=round((self.uhr() - t0) * 1000), warte_ms=warte_ms,
                               wofuer=wofuer)

    def _mit_decke(self, wofuer: str):
        t0 = self.uhr()
        try:  # beim blossen Vergleichen muss die Seite nicht erst fertig gemalt haben
            self._decke = self.darunter.beginne(self.frist_s, ruhig=wofuer not in ("ruhe", "vergleich", "stelle"))
        except OSError as e:
            self._schreibe("video_foto_fehler", grund=str(e)[:120], wofuer=wofuer)
            raise
        try:
            yield self._decke
        finally:
            z, self._decke = self._decke.zahlen, None
            if wofuer not in ("ruhe", "schaut"):  # die kommen mehrmals je Sekunde
                self._schreibe("video_foto", ms=round((self.uhr() - t0) * 1000), wofuer=wofuer, **({"grau_prozent": round(z.anteil_grau * 100, 2), "stellen": z.stellen, "fenster": z.fenster} if z else {}),
                               **({"warum": sorted(set(z.warum))[:4]} if z and z.warum else {}))

    @contextlib.contextmanager
    def mit_buehne(self, was: dict | None = None, wofuer: str = "ausschnitt"):
        """Das Gegenstück zu fuer_foto: Für genau ein Foto ist die Bühne sichtbar, danach ist sie wieder wie vorher, auch nach einem Fehler. was: für die
        Seite, etwa {"nrn": [...]} (buehne.js foto). Gibt ihre Antwort, mit der Lage der Zeichnungen (kasten) in echten Pixeln."""
        with self._sperre:
            if self._tiefe or self._zeigt or self._decke is not None:  # mitten in einem gewöhnlichen Foto wäre sie darauf zu sehen
                raise OSError("Gerade entsteht ein anderes Bild.")
            if not self._lebt():
                raise OSError("Die Bühne läuft nicht, darum gibt es kein Bild der Zeichnungen.")
            t0, self.unsicher, self._zeigt = self.uhr(), True, True  # ab hier braucht jedes gewöhnliche Foto eine Bestätigung, bis das Ende bestätigt ist
            try:
                antwort = self.buehne.frage({"art": "foto", "an": True, **(was or {})}, FOTO_FRIST_S)
                if not self._ok(antwort):
                    self._schreibe("buehne_foto_fehler", grund=self._grund(antwort), wofuer=wofuer)
                    raise OSError(f"Die Bühne liess sich nicht fotografieren: {self._grund(antwort)}.")
                yield antwort
            finally:
                self._zeigt = False
                ok = self._ok(self.buehne.frage({"art": "foto", "an": False}, self.frist_s))
                if ok and not self.an:
                    self.unsicher = False
                self._schreibe("buehne_foto", ms=round((self.uhr() - t0) * 1000), bestaetigt=ok, wofuer=wofuer)
