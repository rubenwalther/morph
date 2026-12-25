"""Verbinden im Hauptprogramm: die Sätze dazu, die Rückfrage "Welcher Chat?", das Vorlesen, die Karten und der Dienst für Weg 3.

Was Claude Code betrifft, steht in verbinden.py, was ein Chat von Morph darf, in bruecke.py. Hier sind nur die Griffe an Mund, Bühne, Karte und Auftrag.
Grundsätze:
- Nichts hält das Ohr auf: Alles, was Claude Code startet oder auf ihn wartet, läuft in einem eigenen Faden, und "Stopp" beendet es sofort.
- Was ein Chat antwortet, wird vorgelesen und gezeigt, nie ausgeführt.
- Solange er verbunden ist, wartet jede Karte auf das Ja (karten): Im fremden Verlauf kann Text stehen, den eine Webseite geschrieben hat.
- Im Protokoll steht nie, was geschrieben oder geantwortet wurde. Die Konsole zeigt nur den gesprochenen Satz, wie bei jedem Auftrag.
"""
from __future__ import annotations

import base64
import threading
import time

from . import konfig as konfigmodul
from . import sprachwahl, texte
from .texte import T
from .verbinden import Sitzung, kurz

AUSWAHL_S = 60.0  # so lange gilt "den zweiten" als Antwort auf "Welcher Chat?"
LISTE_S = 180.0  # so lange gilt "verbinde dich mit dem zweiten Chat" für die zuletzt vorgelesene Liste
ANTWORT_S = 300.0  # so lange wartet er auf die Antwort eines Chats
GLEICH_S, NACHSEHEN_S, ABHOLEN_S = 1.0, 15.0, 20.0  # ein Chat, der zuhört, holt einen Satz sofort; arbeitet er noch, so oft nachsehen; sonst so lange warten
WARTEND_MAX = 3  # so viele Nachrichten dürfen gleichzeitig auf Antwort warten; jede hält einen kleinen Claude Code offen
VORLESEN_MAX = 700  # Zeichen; der Rest steht im Chat
BOTE_MODELL = "claude-haiku-5-5"  # er schreibt nur ab
KEINER = {"keinen", "keiner", "keins", "egal", "nein", "abbrechen", "vergiss es", "none", "neither", "no", "never mind", "nevermind"}
# Was auch im Gespräch mit einem Chat Morph selbst gilt; alles andere geht an den Chat, ausser "Morph" steht davor
EIGENE = ("chat", "wischen", "zettel", "schlaf", "leer")


class _Gestoppt(Exception):
    """Der Nutzer hat Stopp gesagt, während er den Chat noch suchte."""


class Chat:
    def __init__(self, d):
        self.d = d
        self.sitzung: Sitzung | None = None  # Weg 1: mit diesem Chat verbunden
        self.vom_chat = False  # Weg 3: Der laufende Auftrag kommt aus einem Chat
        self.tor = self.dienst = None
        self._liste: tuple[list[Sitzung], float] = ([], -1e9)
        self._frage: tuple[list[Sitzung], float, tuple] | None = None  # offene Rückfrage: Auswahl, seit wann, was danach geschieht
        self._stopp = threading.Event()  # je Zeitraum eines: Nach "Stopp" bekommt das Nächste ein neues
        self._senden = threading.Lock()  # zwei Nachrichten kurz hintereinander kommen in dieser Reihenfolge an
        self._wartend = 0
        self._gezeigt: tuple = (False, "")
        self._wahl = 0  # zählt "Verbinde dich" und "Trenn dich": Nur das Letzte gilt, auch wenn das davor noch sucht
        self._neu_genug: set[tuple] = set()  # Fassungen von Claude Code, die alles Nötige können

    # -- Zustand --------------------------------------------------------------------------------------------------------------
    def karten(self) -> bool:
        """Gilt für jede Freigabe die wartende Karte, nie ein Countdown und nie "ohne Karte"?"""
        return self.sitzung is not None or self.vom_chat or bool(self.tor is not None and self.tor.aktiv())

    def zeigen(self) -> None:
        """Das Zeichen an der Figur: mit welchem Chat er verbunden ist oder welcher gerade zuhört. Schickt nur Änderungen."""
        hoert = self.tor.gespraech() if self.tor is not None else ""
        text = T("chat.schild_hoert", name=kurz(hoert, 22)) if hoert else kurz(self.sitzung.titel, 26) if self.sitzung is not None else ""
        if (neu := (bool(text), text)) != self._gezeigt:
            self._gezeigt = neu
            self.d.buehne.sende({"art": "chat", "an": neu[0], "text": text})

    def loesen(self) -> bool:
        """Weg 1 beenden, ohne etwas zu sagen (auch beim Wechsel von Weg oder Konto: Der Chat gehört zu Claude Code und zu diesem Konto)."""
        war, self.sitzung, self._frage, self._wahl = self.sitzung is not None, None, None, self._wahl + 1
        hirn = getattr(self.d, "wege", {}).get("abo")
        if war and hirn is not None and hasattr(hirn, "verbinde"):
            hirn.verbinde(None)
        if war:
            self.d.protokoll.schreibe("chat", was="getrennt")
        self.zeigen()
        return war

    def stopp(self) -> None:
        """Vom Notstopp: Warten und Zuhören enden sofort. Die Verbindung selbst bleibt."""
        self._frage = None
        alt, self._stopp = self._stopp, threading.Event()
        alt.set()
        if self.tor is not None:
            self.tor.stopp()
        self.zeigen()

    # -- Sätze ----------------------------------------------------------------------------------------------------------------
    def befehl(self, b) -> None:
        """Ein fester Befehl aus weiche.chat_befehl. Kehrt sofort zurück."""
        was, *rest = b.teile
        self._frage = None
        if was == "aus":
            war = self.loesen()
            hoerte = self.tor.trennen() if self.tor is not None else False
            self.zeigen()
            self._antworte(T("chat.aus" if war or hoerte else "chat.war_aus"))
            if war:
                self.d.vorwaermen()
        elif was == "stand":
            self._antworte(T("chat.stand", titel=self.sitzung.titel) if self.sitzung is not None else T("chat.war_aus"))
        elif was == "an" and self.d.weg != "abo":
            self.d.alltag._biete("Schalte auf Abo", T("chat.braucht_abo"))
        elif was in ("sag", "frag") and not rest[0]:
            self.d.frag(T("chat.was"))
        else:
            self._wahl += was == "an"
            self._faden(self._liste_sagen if was == "liste" else self._an if was == "an" else self._sagen, *((was,) if was in ("sag", "frag") else ()), *rest)

    def nimmt(self, b, text: str, mit_taste: bool) -> bool:
        """Gehört dieser Satz einem Chat? Zuerst als Antwort auf "Welcher Chat?", dann als Satz für den Chat, der gerade zuhört."""
        if self._frage is not None and b.art in ("frei", "leer") and self._gewaehlt(text, mit_taste):
            return True
        if not mit_taste or self.tor is None or b.art in EIGENE or not self.tor.gespraech():
            return False
        from .weiche import ohne_weckwort
        if ohne_weckwort(text, self.d.k["ohr"]["weckwoerter"]) is not None:  # "Morph, ..." gilt Morph selbst
            return False
        an = self.tor.lege(text, mit_taste)
        self.d.blase(T("chat.an_chat" if an else "chat.voll"))
        if an:
            self._faden(self._kommt_an, text.strip())
        return True

    def _kommt_an(self, satz: str) -> None:
        """Holt der Chat diesen Satz auch? Hört er zu, sofort; arbeitet er noch am letzten, danach. Ist er fertig, ohne wieder zuzuhören, sagt er das
        niemandem, und früher verschwand hier zehn Minuten lang jeder Satz. Darum weiss es Claude Code: Ist der Chat dort nicht mehr beschäftigt, macht
        Morph den Satz selbst. Kennt Claude Code ihn nicht (Desktop-App), wartet er kurz und fragt dann."""
        stopp, tor = getattr(threading.current_thread(), "stopp", self._stopp), self.tor

        def geholt(s: float) -> bool:
            ende = time.monotonic() + s
            while tor.postfach.liegt(satz):
                if stopp.wait(0.05):
                    return True
                if time.monotonic() >= ende:
                    return False
            return True
        if geholt(GLEICH_S):
            return
        while (zustand := self._zustand()) == "busy":
            tor.arbeitet()
            if geholt(NACHSEHEN_S):
                return
        if not zustand and geholt(ABHOLEN_S) or not (rest := tor.zurueck(satz)) or stopp.is_set():
            return
        self.zeigen()
        self.d.protokoll.schreibe("chat", was="hoert_nicht_mehr", sicher=bool(zustand))
        if zustand:
            self.d.blase(T("chat.selbst"))
            for s in rest:
                self.d.alltag.vormerken(s, True)
        else:
            self._antworte(T("chat.hoert_nicht"))
            self.d.alltag.vormerken(" ".join(rest), True, erst_fragen=True)

    def _zustand(self) -> str:
        """Der Chat, der zuletzt zuhörte: "busy" (er arbeitet), "idle" (er ist fertig oder zu) oder "" (nicht zu erfahren). Mehrere im selben Ordner: Solange
        einer davon arbeitet, könnte er es sein."""
        import os
        from . import verbinden as v
        from .abo import finde_claude, umgebung
        if not self.tor.gespraech():
            return "idle"
        ort, claude, env = self.tor.ort(), finde_claude(), umgebung(self.d.k["gehirn"].get("konto", "privat"))
        if not ort or not claude:
            return ""
        if tuple(claude) not in self._neu_genug:
            if not v.kennt_schalter(claude, env):
                return ""
            self._neu_genug.add(tuple(claude))

        def gleich(o) -> bool:
            return isinstance(o, str) and os.path.normcase(os.path.realpath(o)) == os.path.normcase(os.path.realpath(ort))
        da = {str(e.get("status")) for e in v.laufende(claude, env).values() if gleich(e.get("cwd"))}
        return "busy" if "busy" in da else "idle" if da == {"idle"} else ""

    def _gewaehlt(self, text: str, mit_taste: bool) -> bool:
        from .verbinden import antwort_auf_frage
        from .weiche import norm, ohne_weckwort
        liste, seit, danach = self._frage
        if time.monotonic() - seit > AUSWAHL_S:
            self._frage = None
            return False
        t = norm(ohne_weckwort(text, self.d.k["ohr"]["weckwoerter"]) or text)
        s = None if t in KEINER else antwort_auf_frage(t, liste)
        if s is None and t not in KEINER:
            return False

        def nimm(taste: bool = True) -> None:
            self._frage = None
            self._faden(danach[0], s, *danach[1:])
        if s is not None and not mit_taste:  # wer mitliest, entscheidet nur er: ein Klick
            from .ohnemodi import Danach
            self.d.alltag._biete(Danach("", nimm, echte=True), T("soll.chat", titel=s.titel), stufe="immer", sagt=self._antworte)
            return True
        self._frage = None
        if s is None:
            self.d.blase(T("chat.keiner_gewaehlt"))
        else:
            nimm()
        return True

    def _antworte(self, satz: str) -> None:
        """Wie Dirigent.antwort, nur ohne Weckwort in der Stimme: Der Titel eines Chats ("Morph bauen") ist fremder Text."""
        print(T("kon.fest", satz=satz), flush=True)
        self.d.blase(satz)
        self.d.mund.sage(self._leise(satz))

    def _weiter(self) -> None:
        """In einem Faden von hier, nach jedem Warten auf Claude Code: Hat er inzwischen Stopp gesagt, geschieht nichts mehr davon."""
        if getattr(threading.current_thread(), "stopp", self._stopp).is_set():
            raise _Gestoppt

    def _faden(self, was, *teile) -> None:
        def los():
            try:
                was(*teile)
            except _Gestoppt:
                pass
            except Exception as e:  # nie still enden
                self.d.protokoll.schreibe("programmfehler", grund=type(e).__name__, wo="chat")  # ohne Text: Darin könnte die Nachricht stehen
                self._antworte(T("programmfehler", name=type(e).__name__))
        faden = threading.Thread(target=texte.mitnehmen(los), daemon=True)
        faden.wahl = self._wahl
        faden.stopp = self._stopp  # der Stand von jetzt: Ein Stopp danach gilt auch, solange er noch sucht
        faden.start()

    # -- Welcher Chat? --------------------------------------------------------------------------------------------------------
    def _claude(self, warum: str = "") -> tuple[list[str], dict] | None:
        """Claude Code und seine Umgebung; None, wenn es fehlt oder zu alt ist (dann hat er es gesagt). Ein altes `claude` nähme "agents --json" sonst
        für eine Frage an Claude."""
        from .abo import finde_claude, umgebung
        from .verbinden import kennt_schalter
        claude, env = finde_claude(), umgebung(self.d.k["gehirn"].get("konto", "privat"))
        if not claude:
            self._antworte(T("chat.kein_claude"))
            return None
        neu_genug = tuple(claude) in self._neu_genug or kennt_schalter(claude, env)
        self._weiter()
        if not neu_genug:
            self._antworte(T("chat.f.alt") + warum)
            return None
        self._neu_genug.add(tuple(claude))  # nur ein Ja merken: Nach einem Update gilt es sofort
        return claude, env

    def _sitzungen(self, claude, env) -> list[Sitzung]:
        from . import verbinden as v
        liste = v.sitzungen(v.konfigordner(env), v.laufende(claude, env))
        self._weiter()
        return liste

    def _fragen(self, liste: list[Sitzung], *danach) -> None:
        from .verbinden import VORGELESEN, ansage
        liste = liste[:VORGELESEN]
        self._liste, self._frage = (liste, time.monotonic()), (liste, time.monotonic(), danach)
        self._antworte(T("chat.welcher", liste=ansage(liste)))

    def _suche(self, wort: str, liste: list[Sitzung]) -> list[Sitzung]:
        """Eine Nummer meint die Liste, die er eben vorgelesen hat, sonst die jetzige."""
        from .verbinden import _nummer, _worte, waehle
        alt, seit = self._liste
        nummer = _nummer([w for w in _worte(wort) if w not in ("one", "chat")] or _worte(wort))
        if nummer is not None and alt and time.monotonic() - seit < LISTE_S:
            da = {s.id: s for s in liste}
            return [da.get(s.id, s) for s in waehle(wort, alt)]
        return waehle(wort, liste)

    def _liste_sagen(self) -> None:
        from .verbinden import VORGELESEN, ansage
        if (da := self._claude()) is None:
            return
        alle = self._sitzungen(*da)
        liste = ([s for s in alle if s.laeuft] or alle)[:VORGELESEN]
        self._liste = (liste, time.monotonic())
        offen = any(s.laeuft for s in liste)
        self._antworte(T("chat.liste" if offen else "chat.liste_alt", liste=ansage(liste)) if liste else T("chat.keiner"))

    # -- Weg 1: mitwissen -----------------------------------------------------------------------------------------------------
    def _an(self, wort: str, danach: str) -> None:
        if (da := self._claude(" " + T("chat.f.alt_warum"))) is None:
            return
        if not (liste := self._sitzungen(*da)):
            self._antworte(T("chat.keiner"))
        elif not (treffer := self._suche(wort, liste)):
            self.d.alltag._biete("Welche Chats sind offen?", T("chat.unbekannt", name=kurz(wort, 40)), sagt=self._antworte)
        elif len(treffer) > 1:
            self._fragen(treffer, self._verbinde, danach)
        else:
            self._verbinde(treffer[0], danach)

    def _verbinde(self, s: Sitzung, danach: str = "") -> None:
        if getattr(threading.current_thread(), "wahl", self._wahl) != self._wahl:  # inzwischen getrennt oder mit einem anderen verbunden
            return
        hirn = self.d.wege.get("abo")
        if self.d.weg != "abo" or hirn is None:  # inzwischen umgeschaltet
            self.d.alltag._biete("Schalte auf Abo", T("chat.braucht_abo"))
            return
        self.sitzung = s
        hirn.verbinde(s)
        self.d.protokoll.schreibe("chat", was="verbunden", offen=s.laeuft)
        self.zeigen()
        self._antworte(T("chat.an", titel=s.titel))
        if danach:  # "Verbinde dich mit dem Chat und sag mir, was wir entschieden haben"
            self.d.alltag.vormerken(danach, True)  # nicht als Satz: Ist gerade eine Karte offen, wäre er sonst die Antwort darauf

    # -- Weg 2: reden ---------------------------------------------------------------------------------------------------------
    def _sagen(self, was: str, nachricht: str, wort: str) -> None:
        if (da := self._claude()) is None:
            return
        offen = [s for s in self._sitzungen(*da) if s.laeuft and s.name]
        if wort:
            treffer = self._suche(wort, offen)
        elif self.sitzung is not None:  # verbunden: nur dieser, nie ein anderer, der zufällig läuft
            treffer = [s for s in offen if s.id == self.sitzung.id]
            if not treffer:
                self._antworte(T("chat.zu", titel=self.sitzung.titel))
                return
        else:
            treffer = offen
        if len(treffer) > 1:
            self._fragen(treffer, self._sende, was, nachricht)
        elif treffer:
            self._sende(treffer[0], was, nachricht)
        elif wort and offen:
            self.d.alltag._biete("Welche Chats sind offen?", T("chat.unbekannt", name=kurz(wort, 40)), sagt=self._antworte)
        else:
            self._antworte(T("chat.keiner_offen"))

    def _sende(self, s: Sitzung, was: str, nachricht: str) -> None:
        from .verbinden import sag_dem_chat
        if self._wartend >= WARTEND_MAX:
            self._antworte(T("chat.viele"))
            return
        if (da := self._claude()) is None:
            return
        claude, env = da
        stopp, self._wartend = getattr(threading.current_thread(), "stopp", self._stopp), self._wartend + 1
        self._senden.acquire()
        frei = threading.Semaphore(1)

        def raus() -> None:  # die nächste Nachricht darf los, sobald diese draussen ist; genau einmal
            if frei.acquire(blocking=False):
                self._senden.release()

        def gesendet() -> None:
            raus()
            self._antworte(T("chat.gesendet"))
        try:
            if stopp.is_set():
                return
            self.d.blase(T("chat.sende", titel=s.titel))
            stand = sag_dem_chat(claude, s, T(f"chat.nachricht.{was}", text=" ".join(nachricht.split())), BOTE_MODELL, konfigmodul.datenordner() / "abo", env,
                                 warte_s=ANTWORT_S, stopp=stopp, bei_gesendet=gesendet)
        finally:
            raus()
            self._wartend -= 1
        self.d.protokoll.schreibe("chat_nachricht", gesendet=stand.gesendet, antwort=stand.antwort is not None, gestoppt=stopp.is_set())
        if not stopp.is_set():
            self._ergebnis(s, stand, stopp)

    def _ergebnis(self, s: Sitzung, stand, stopp: threading.Event) -> None:
        if stand.fehler and not stand.gesendet:
            self._antworte(stand.fehler)
        elif stand.antwort is None:
            self._antworte(T("chat.keine_antwort"))
        else:
            with sprachwahl.wie_im_text(stand.antwort):  # eine Stimme von "antwortet" bis zum Schluss
                self._vorlesen(T("chat.antwortet", titel=s.titel), stand.antwort, stopp)

    def _vorlesen(self, wer: str, text: str, stopp: threading.Event) -> None:
        """Die Antwort des Chats in Blase und Stimme. Läuft gerade etwas, wartet er damit; nach "Stopp" kommt sie nicht mehr."""
        ende = time.monotonic() + ANTWORT_S
        while (self.d.beschaeftigt() or self.d.freigabe.offen or self.d.mund.spricht.is_set()) and time.monotonic() < ende:
            if stopp.wait(0.1):
                return
        if stopp.is_set():
            return
        teil = kurz(text, VORLESEN_MAX)
        self.d.blase(f"{wer} {teil}")
        with self.d.als("ergebnis"):
            self.d.mund.sage(self._leise(f"{wer} {teil}") + (" " + T("chat.mehr") if teil.endswith("…") else ""))

    def _leise(self, text: str) -> str:
        """Titel und Antworten sind fremder Text: beim Vorlesen ohne Weckwort."""
        from .weiche import ohne_weckworte
        return ohne_weckworte(text, self.d.k["ohr"]["weckwoerter"])

    # -- Weg 3: der Chat benutzt Morph ----------------------------------------------------------------------------------------
    def dienst_start(self) -> None:
        """Nur mit [verbinden] an = true. Klappt es nicht, läuft Morph ohne diesen Dienst weiter."""
        from . import bruecke as br
        datei = br.verbindungsdatei(konfigmodul.datenordner())
        self._datei_weg(datei)  # von einem Absturz: Port und Token gelten nicht mehr
        if not konfigmodul.verbinden_an(self.d.k):
            return
        try:
            self.tor = br.ChatTor({"sprich": self._sprich, "zettel": self._zettel, "bild": self._bild, "auftrag": self._auftrag}, self._karte, self.d.protokoll)
            self.tor.halt = self.d.stopp.set
            self.dienst = br.chat_dienst(self.tor, self.d.protokoll).start()
            br.verbindung_schreiben(datei, self.dienst.url, self.dienst.token)
            self.d.protokoll.schreibe("chat_dienst", an=True)
        except OSError as e:
            if self.dienst is not None:
                self.dienst.ende()
            self.tor = self.dienst = None
            self.d.protokoll.schreibe("chat_dienst", an=False, grund=type(e).__name__)

    @staticmethod
    def _datei_weg(datei) -> None:
        try:
            datei.unlink(missing_ok=True)
        except OSError:  # Windows: Eine Brücke liest sie gerade; was darin steht, gilt ohnehin nicht mehr
            pass

    def neu_stellen(self) -> None:
        """[verbinden] an wurde umgestellt, während er läuft."""
        self.ende()
        self.dienst = self.tor = None
        self.dienst_start()

    def ende(self) -> None:
        """Beim Beenden: nichts wartet mehr, der Dienst ist zu, die Datei mit dem Token weg."""
        from .bruecke import verbindungsdatei
        self.stopp()
        if self.dienst is not None:
            self._datei_weg(verbindungsdatei(konfigmodul.datenordner()))
            self.dienst.ende()

    def _karte(self, art: str, wer: str, text: str) -> str:
        """Die wartende Karte für einen Chat. "besetzt", solange Morph selbst arbeitet (zwei Karten zugleich wären nicht zu unterscheiden) oder der Nutzer
        gerade spricht oder ihm antwortet."""
        d = self.d
        with d._satz_sperre:
            if d.beschaeftigt() or d.freigabe.offen or getattr(d, "_spiel", False) or getattr(d, "aufnahme", None) is not None or d.alltag.nutzer_dran():
                return "besetzt"
            d.stopp.clear()  # ein altes Stopp gälte sonst als Nein
            d.freigabe.offen = True  # schon hier: Ein Satz in diesem Augenblick gehört der Karte und startet keinen Auftrag
        try:
            ja = d.freigabe.frage(T(f"chat.karte.{art}"), wer, text or T("chat.karte.erklaerung"))
        except Exception:
            d.freigabe.offen = False  # sonst landete alles, was der Nutzer sagt, bei einer Karte, die es nicht gibt
            raise
        self.zeigen()
        return "ja" if ja else "zeit" if d.freigabe.grund == "zeit" else "nein"

    def _sprich(self, arg: dict) -> str:
        from .bruecke import S_BESETZT, Abgelehnt
        if self.d.freigabe.offen:  # solange die Stimme läuft, zählt ein "Nein" ohne Taste nicht: nie in eine Karte hineinreden
            raise Abgelehnt(S_BESETZT)
        self.d.blase(arg["text"])
        with sprachwahl.wie_im_text(arg["text"]):
            self.d.mund.sage(self._leise(arg["text"]))
        return "Gesagt."

    def _zettel(self, arg: dict) -> str:
        from .bruecke import Abgelehnt
        from .zettel import EIGEN, ZettelFehler
        if " ".join(arg["name"].lower().split()) == EIGEN:
            raise Abgelehnt("Dieser Merkzettel gehört Morph. Einen anderen Namen nehmen.")
        try:
            self.d.zettel.setze(arg["name"], dazu=arg["punkte"])
        except ZettelFehler as e:
            raise Abgelehnt(str(e)) from None
        return "OK, steht auf dem Merkzettel."

    def _bild(self, arg: dict) -> list[dict]:
        """Dasselbe geschwärzte Bild, das Morph selbst schickt. Ändert nichts daran, worauf sich seine Klicks beziehen."""
        augen = self.d.augen
        jpeg, *_ = augen.vorab(augen.arbeits_schirm())
        return [{"type": "image", "data": base64.b64encode(jpeg).decode(), "mimeType": "image/jpeg"}]

    def auftrag_zu_ende(self) -> None:
        """Noch im Faden des Auftrags: Gleich danach beginnt vielleicht schon ein Satz des Nutzers, und der ist nicht vom Chat."""
        self.vom_chat = False

    def _auftrag(self, arg: dict) -> str:
        """Der gewöhnliche Weg eines Auftrags, mit Pförtner und Karten, als käme er über das Weckwort: nie ein Countdown, nie Persistent-Modus."""
        from .bruecke import S_BESETZT, S_GRUND, Abgelehnt
        d = self.d
        try:
            with d._satz_sperre:
                if d.beschaeftigt() or d.freigabe.offen or getattr(d, "_beendet", False) or getattr(d, "aufnahme", None) is not None:  # offen: die Karte eines anderen Chats; macht der Nutzer etwas vor, landeten Morphs Klicks in seinem Ablauf
                    raise Abgelehnt(S_BESETZT)
                if d.stopp.is_set():  # nach dem Ja auf der Karte, die ein altes löscht: auftrag() löschte auch dieses
                    raise Abgelehnt(S_GRUND["stopp"])
                d._mit_taste_jetzt, d._satzende_jetzt, self.vom_chat = False, None, True
                with texte.in_sprache(texte.grundsprache()):  # die Worte des Chats, nicht seine: Geantwortet wird in der eingestellten Sprache
                    d.auftrag(arg["text"])
                arbeit = d.arbeit
            arbeit.join()
        finally:
            self.vom_chat = False
        e = getattr(arbeit, "ergebnis", None)
        if e is None:
            raise Abgelehnt("Morph konnte den Auftrag nicht zu Ende bringen.")
        if e.art != "fertig":
            raise Abgelehnt(f"Nicht fertig ({e.art}): {e.text}")
        return e.text
