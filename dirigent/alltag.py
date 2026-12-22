"""Was zwischen den Aufträgen stört: Sätze, die während der Arbeit verloren gingen, ein "ja", das niemand annahm, Fragen nach Morph selbst.

- Spricht der Nutzer, während ein Auftrag läuft, wird der Satz vorgemerkt und danach ausgeführt. Der Nutzer sieht dann vielleicht nicht mehr
  zu, darum gibt es dafür nie einen Countdown, immer die wartende Karte (nur_karte). "Stopp" und die Maus löschen, was vorgemerkt ist.
- Braucht etwas die Sprechtaste, muss er den Satz nicht wiederholen: Taste halten und "ja" sagen (Angebot). Ohne Taste gilt das "ja" nie.
- Nach einer Rückfrage hört er kurz ohne Weckwort auf die Antwort. Was dort ohne Taste kommt, hat dieselben Rechte wie nach dem Weckwort.

Ein eigener Faden nur zum Nachholen. d: das Hauptprogramm (__main__.Dirigent).
"""
from __future__ import annotations

import re
import threading
import time

from . import konfig as konfigmodul
from .gewohnheiten import ist_korrektur
from .hilfe import ANGEBOTE
from .texte import T
from .weiche import STUFEN, Befehl, ja_zum_angebot, norm, nur_mit_taste, ohne_weckwort, ohne_weckworte, stopp_am_anfang

VORGEMERKT_MAX = 5
ALT_S = 600  # so lange nach dem Satz führt er ihn noch aus, danach fragt er zuerst
EBEN_S = 3  # nur "Stopp, nimm die andere" läuft so schnell an, dass der Satz noch als eben gesagt gilt; alles Vorgemerkte sonst: nie ein Countdown
ANGEBOT_S = 60
FRAGE_S = 12  # nach einer Rückfrage: so lange gilt ein Satz ohne Weckwort als Antwort
FRISCH_S = 600  # so lange weiss Claude noch, worum es ging (hirn: Verlauf)
EIGENE = frozenset({"hilfe", "stand", "warum", "dank", "still", "lassen", "dran", "stimme"})
# Während ein Auftrag läuft, sofort: zeigt nur etwas, oder macht es sicherer. Alles andere wird vorgemerkt
SOFORT = EIGENE | {"kosten", "speicher", "wischen"}
SOFORT_AUCH = frozenset({("zettel", "an"), ("zettel", "aus"), ("persistent", "aus"), ("ohr", "morph"), ("zahlwoerter", "an"), ("chat", "aus"), ("chat", "stand")})
BESPRECHUNG = ("zoom", "teams", "webex", "google meet", "meet -")  # dort meint "Mikrofon aus" das der Besprechung


def _ist_frage(text: str) -> bool:
    return text.rstrip(" \"»”)").endswith("?")


class Alltag:
    def __init__(self, d):
        self.d = d
        self.vorgemerkt: list[tuple[float, str, bool, bool]] = []  # (wann, Satz, mit Taste, erst nach einem Stopp gesagt)
        self.angebot: tuple[float, str] | None = None
        self.frage_bis = 0.0
        self.nachgeholt = False  # der laufende Auftrag war vorgemerkt: nie ein Countdown
        self.letzte_art, self.seit = "fertig", time.monotonic()
        self._frage_kommt = self._holt_nach = False
        self.spielt_nach = False  # ein Satz, der schon ihm galt, kommt nochmals durch: nie an einen Claude-Chat, der gerade zuhört
        self._stopps_davor: int | None = None  # solange etwas Vorgemerktes anläuft: der Stand der Notstopps davor
        self._faden: threading.Thread | None = None
        self._sperre, self._ersatz = threading.Lock(), threading.Lock()  # _ersatz: nur wo das Hauptprogramm keine eigene hat (Tests)

    # -- ein Satz ------------------------------------------------------------------------------------------------------
    def nimmt(self, b: Befehl, text: str, mit_taste: bool, direkt: bool) -> bool:
        """Vom Hauptprogramm, vor allem anderen: True, wenn der Satz hier erledigt ist."""
        d, offen, gefragt = self.d, self.erwartet_antwort(), time.monotonic() < self.frage_bis
        angebot, self.angebot, self.frage_bis, self._frage_kommt = self.angebot, None, 0.0, False
        if b.art in ("stopp", "tafel"):
            return False
        if self._ja_zu(angebot, text):
            if mit_taste:
                self._nochmals(angebot[1], True)
            else:
                self.angebot = angebot
                d.antwort(T("angebot.halten"))
            return True
        if d.beschaeftigt():
            return self._waehrend(b, text, mit_taste, direkt)
        self.nachgeholt, self.letzte_art, self.seit = self._holt_nach, "fertig", time.monotonic()
        if b.art == "weiter":
            return self._weiter(text, mit_taste)
        if self._doch_fuer_claude(b, text):
            d.auftrag(text)
            return True
        if b.art in EIGENE and not (direkt or offen):  # im Modus "immer" sagt auch ein Video "Danke" oder "Vergiss es"
            d.protokoll.schreibe("ignoriert", grund=f"{b.art}, nicht an ihn gerichtet")
            return True
        if not mit_taste and nur_mit_taste(b, konfigmodul.einstellungen_nur_mit_taste(d.k)):
            return self._ohne_taste(b, text, not gefragt)  # wartet Claude auf eine Antwort, gehört das nächste "Ja" ihr
        if b.art in EIGENE:
            return self._eigen(b)
        return False

    def _nochmals(self, text: str, mit_taste: bool) -> None:
        self.spielt_nach = True
        try:
            self.d._satz(text, mit_taste)
        finally:
            self.spielt_nach = False

    @staticmethod
    def _ja_zu(angebot, text: str) -> bool:
        return angebot is not None and time.monotonic() - angebot[0] < ANGEBOT_S and ja_zum_angebot(text)

    def meint_angebot(self, text: str) -> bool:
        """Ein "ja" zu dem, was er gerade angeboten hat, und die Antwort auf seine Rückfrage gehören ihm, auch wenn ein Claude-Chat zuhört."""
        return self.spielt_nach or time.monotonic() < self.frage_bis or self._ja_zu(self.angebot, text)

    def _doch_fuer_claude(self, b: Befehl, text: str) -> bool:
        """"Zeig meine Notizen" ohne Merkzettel meint wohl OneNote, "Mikrofon aus" in einer Zoom-Vorlesung das von Zoom, "Egal" nach "Analysis oder
        Physik?" ist eine Antwort."""
        if b.art == "lassen" and "egal" in text.lower():
            verlauf = getattr(getattr(self.d, "hirn", None), "verlauf", None)
            return bool(verlauf) and time.monotonic() - verlauf[-1][0] < 120 and _ist_frage(verlauf[-1][2])
        if b.art == "zettel" and b.teile[0] == "an" and "notiz" in text.lower():
            return not getattr(getattr(self.d, "zettel", None), "zettel", True)
        return b.art == "schlaf" and re.search(r"mi[ck]ro", text, re.I) is not None and any(self.d.haende.finde_fenster(n) for n in BESPRECHUNG)

    def _weiter(self, text: str, mit_taste: bool) -> bool:
        """"Mach weiter" weckt ihn, wenn er schläft; sonst geht es mit dem letzten Auftrag weiter, statt nur "Wieder da" zu sagen."""
        d = self.d
        verlauf = getattr(getattr(d, "hirn", None), "verlauf", None)
        if d.figur.schlaeft or not verlauf or time.monotonic() - verlauf[-1][0] > FRISCH_S:
            return False
        dauer = getattr(d, "dauer", None)
        if dauer is not None and dauer.stand.ziel and not dauer.stand.fertig and verlauf[-1][1].strip() == dauer.stand.ziel:
            b = Befehl("dauer", text, ("", "weiter"))
            if not mit_taste:
                return self._ohne_taste(b, "Langer Auftrag weiter")
            d.auftrag(text, b)
            return True
        d.auftrag(text)
        return True

    def _ohne_taste(self, b: Befehl, text: str, anbieten: bool = True) -> bool:
        """Umstellen und Schliessen nur mit gehaltener Sprechtaste, getippt oder im Menü, nie über das Weckwort allein (das kann auch ein
        Video sagen). Nie an Claude weiterreichen, der würde es sonst selbst versuchen. Dafür genügt danach ein "ja" mit Taste."""
        d = self.d
        d.protokoll.schreibe("ignoriert", grund=f"{b.art} ohne Taste")
        satz = {"zahlwoerter": "zahlwoerter.nur_taste", "schliessen": "nur_taste.schliessen", "dauer": "nur_taste.dauer", "persistent": "nur_taste.persistent", "chat": "nur_taste.chat"}.get(b.art, "nur_taste.einstellung")
        if anbieten:
            self.angebot = (time.monotonic(), text)
        d.antwort(T(satz, weck=d.weckname()) + (f" {T('angebot.taste')}" if anbieten else ""))
        return True

    # -- während ein Auftrag läuft -------------------------------------------------------------------------------------
    def _waehrend(self, b: Befehl, text: str, mit_taste: bool, direkt: bool) -> bool:
        d = self.d
        if b.art == "leer":
            return True
        if not direkt:  # Modus "immer": vielleicht ein Video. Nur die Blase, und sie sagt, wie es doch geht
            d.protokoll.schreibe("ignoriert", grund="Auftrag läuft noch")
            d.buehne.sende({"art": "sage", "text": T("blase.noch_dran_weck", weck=d.weckname())})
            return True
        if b.art == "lassen":  # "Abbrechen", "Vergiss es": der laufende Auftrag ist gemeint
            d.notstopp()
            return True
        if (b.art in SOFORT or (b.art, *b.teile[:1]) in SOFORT_AUCH) and (mit_taste or not nur_mit_taste(b, konfigmodul.einstellungen_nur_mit_taste(d.k))):
            if b.art == "chat":
                d.chat.befehl(b)
                return True
            return self._eigen(b) if b.art in EIGENE else d.fest(b)
        if mit_taste and ist_korrektur(text):  # "Nein, ich meinte die andere": der laufende ist falsch, nicht erst zu Ende bringen
            d.notstopp()
        if b.art == "weiter":  # er ist ja dran
            d.buehne.sende({"art": "sage", "text": T("blase.noch_dran")})
            return True
        if not self.vormerken(text, mit_taste):
            return False
        d.buehne.sende({"art": "sage", "text": T("blase.vorgemerkt", satz=text[:80])})
        if time.monotonic() - getattr(d, "_noch_dran_zuletzt", -1e9) > 15:
            d._noch_dran_zuletzt = time.monotonic()
            d.mund.sage(T("vorgemerkt"))
        return True

    def vormerken(self, text: str, mit_taste: bool) -> bool:
        if len(self.vorgemerkt) >= VORGEMERKT_MAX:
            return False
        self.d.protokoll.schreibe("vorgemerkt", taste=mit_taste, laenge=len(text))
        with self._sperre:  # der Faden endet nur unter derselben Sperre: So bleibt nie ein Satz liegen
            self.vorgemerkt.append((time.monotonic(), text, mit_taste, self.d.stopp.is_set()))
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
        self.vorgemerkt, self.angebot, self._frage_kommt, self.frage_bis = [], None, False, 0.0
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
            wann, text, mit_taste, danach = self.vorgemerkt.pop(0)
            if self.letzte_art == "gestoppt" and not danach:  # er nahm die Maus: dann nichts von selbst weiter
                d.blase(T("vorgemerkt.weg", satz=text[:80]))
            elif time.monotonic() - wann > ALT_S:
                self.vorgemerkt, self.angebot = [], (time.monotonic(), text)
                d.antwort(T("vorgemerkt.alt", satz=ohne_weckworte(text[:120], d.k["ohr"]["weckwoerter"])))  # das Mikrofon hört mit
            else:
                self._ausfuehren(text, mit_taste, time.monotonic() - wann > EBEN_S)
        except IndexError:  # Notstopp in genau diesem Augenblick: nichts mehr da
            pass
        except Exception as e:  # nie den Faden still sterben lassen
            d.protokoll.schreibe("fehler_satz", grund=repr(e)[:300])
        finally:
            if self.ueberholt():
                d.stopp.set()  # der Notstopp kam, als der Auftrag schon anlief
            self._stopps_davor = None

    def _ausfuehren(self, text: str, mit_taste: bool, lange_her: bool) -> None:
        """Wie eben gesagt, aber ohne so zu tun, als wäre der Nutzer gerade da (_zuletzt_da)."""
        d, da = self.d, getattr(self.d, "_zuletzt_da", -1e9)
        d._satzende_jetzt = d._satz_nr = None
        self._holt_nach = lange_her
        try:
            self._nochmals(text if mit_taste else f"{d.weckname()}, {text}", mit_taste)
        finally:
            self._holt_nach, d._zuletzt_da = False, da

    # -- Rückfragen ----------------------------------------------------------------------------------------------------
    def ende(self, art: str, text: str) -> None:
        """Vor dem Schlusssatz eines Auftrags. Endet er mit einer Frage, hört er danach kurz auf die Antwort."""
        self.letzte_art = art
        self._frage_kommt = art == "fertig" and _ist_frage(text)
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
        if b.art in ("dank", "still", "lassen"):
            if b.art == "still":
                d.mund.still()
            d.blase(T({"dank": "blase.gern", "still": "blase.still", "lassen": "blase.okay"}[b.art]))
            print(T("kon.fest", satz=b.art), flush=True)
        elif b.art == "hilfe":
            self._hilfe(*b.teile)
        elif b.art == "stimme":
            d.antwort(self.stimme(b.teile[0] == "an"))
        elif b.art == "dran":
            d.antwort(T("dran.arbeit", s=round(time.monotonic() - self.seit)) if d.beschaeftigt() else T("dran.da"))
        else:
            d.antwort(self.stand() if b.art == "stand" else self.warum())
        return True

    def _hilfe(self, thema: str, wie: str) -> None:
        d = self.d
        if not thema:
            if not d.beschaeftigt():
                self._liste_zeigen()
            d.antwort(T("hilfe.alles"))
            return
        befehl = ANGEBOTE.get(thema, ("", ""))[wie == "aus"]
        d.antwort(T(f"hilfe.{thema}") + (" " + T("angebot.soll") if befehl else ""))
        if befehl:
            self.angebot = (time.monotonic(), befehl)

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
        name = next((n for n in ("opus", "sonnet", "haiku", "fable") if n in g["modell"]), g["modell"]).capitalize()
        hoert = T("stand.hoert_immer") if d.immer() else T("stand.hoert_weck", weck=d.weckname()) if d.k["ohr"]["immer_zuhoeren"] else T("stand.hoert_taste")
        satz = T("stand.satz", modell=name if d.weg != "lokal" else str(g.get("lokal_modell", "Ollama")), weg=T(f"stand.weg.{d.weg}"),
                 stufe=STUFEN.index(g["gruendlichkeit"]) + 1 if g["gruendlichkeit"] in STUFEN else 1, hoert=hoert)
        ordner = getattr(d, "ordner", None)
        an = [n for n, ist in ((T("persistent.menue"), konfigmodul.persistent(d.k)), (T("app.videomodus_an").rsplit(" ", 1)[0], (d.k.werte.get("buehne") or {}).get("videomodus") is True),
                               (getattr(ordner, "name", ""), ordner is not None and ordner.an_ist)) if ist]
        return satz + (" " + T("stand.an", was=", ".join(an)) if an else "")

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
