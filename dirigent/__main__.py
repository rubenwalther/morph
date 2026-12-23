"""Dirigent starten und prüfen. Jeder Unterbefehl hat einen deutschen und einen englischen Namen (beide gelten).

  uv run morph start                       normal starten
  uv run morph start --tippen              ohne Mikrofon: Aufträge im Fenster eintippen
  uv run morph schluessel anthropic        API-Schlüssel sicher im Windows-Tresor ablegen (auch: google); englisch: key
  uv run morph pruefen [stufe]             Prüfleiter, siehe README; englisch: check
  uv run morph einrichten api|claude-code|local   womit er denkt; englisch: setup
  uv run morph bericht [n|messung]         englisch: report [n|measure]
  uv run morph taste                       Sprechtaste wählen; englisch: hotkey
  uv run morph verbinden [aus]             Claude-Chats dürfen Morph benutzen (fragt vorher); englisch: connect
  uv run morph deinstallieren              Verknüpfungen, Schlüssel und Datenordner entfernen; englisch: uninstall

Was in der Konsole steht, folgt [ohr] sprache (texte.T, Schlüssel "kon."); die Protokolldatei bleibt deutsch.
"""
from __future__ import annotations

import argparse
import errno
import functools
import getpass
import json
import queue
import re
import sys
import threading
import time

from . import einrichten
from . import konfig as konfigmodul
from . import bewegung, mikrofon, sofort, sprachwahl, tempo
from . import texte as textmodul
from . import zettel as zettelmodul
from .protokoll import fuers_protokoll, stelle
from . import stimmen
from .texte import TEXTE, T, uebersetze
from .texte import setze as texte_setzen
from .texte import sprache as texte_sprache

# Freigaben der Helfer des Schwarms, solange der Nutzer da ist: Countdown von 1 Sekunde statt wartender Karte, mit jedem Modell (die
# Helfer arbeiten nur im eigenen, nicht angemeldeten Chromium). Bezahlen, Passwörter und gesperrte Seiten bleiben verboten.
SCHWARM_COUNTDOWN_S = 1.0
EILIG_S = 300  # nach "Schneller!": so lange denkt er weniger nach
_LIES_WAS = re.compile(r"\b(?:die|der|den|diese[nrs]?|meine[nr]?)\s+(?!(?i:markiert|text\b|satz\b|absatz\b|stelle\b))\w{3,}|\bdas\s+[A-ZÄÖÜ]\w{2,}|\b(?:mails?|nachricht\w*|seite|artikel|antwort|dokument)\b")
HINEIN_S = 1.0  # nach dem Loslassen der Taste: so lange gilt er noch als mitten im Hineinreden
GESCHAFFT_AB_S = 20.0  # ab so langen Aufträgen zeichnet die Figur einen Haken, bei kurzen nervt es
AUFNAHME_SPERRE = threading.Lock()  # wer die Aufnahme beim Vormachen beendet, nimmt sie allein (Dirigent._aufnahme_nehmen)
# "Dirigent beenden" / "Alles beenden": Rückgabewert des Prozesses, daran erkennt die App ein gewolltes Ende (kein Neustart)
EXIT_SELBST, EXIT_ALLES = 10, 11
EXIT_NEU = 14  # "Starte dich neu": Die App startet ihn gleich wieder
BEENDEN_FRIST_S = 8.0  # spätestens dann ist er weg, auch wenn ein Schritt hängt
FRUEH_STOPP_GILT_S = 5.0  # kam "Stopp" schon aus dem Mitgeschriebenen, löst dieselbe Aufnahme im Endergebnis nicht nochmals aus
ZWEIT = f"anthropic_{konfigmodul.ZWEITKONTO}"  # API-Schlüssel des zweiten Kontos im Tresor
SCHLUESSEL = ("anthropic", ZWEIT, "google", "gemini")  # gemini: Gemini-API für den Schwarm; google: nur die Stimme
STUFEN = ("system", "bild", "buehne", "mikrofon", "erkennung", "schluessel", "stimme", "uia", "probe", "rechner", "speicher", "selbst")
# Englische Namen der Stufen ("check mic"); die deutschen gelten weiter
STUFEN_EN = {"system": "system", "bild": "screenshot", "buehne": "overlay", "mikrofon": "mic", "erkennung": "recognition",
             "schluessel": "key", "stimme": "voice", "uia": "uia", "probe": "probe", "rechner": "calculator", "speicher": "memory", "selbst": "self"}
STUFEN_AUCH = {"microphone": "mikrofon", "all": "alle", "alle": "alle"}  # weitere Namen, die auch gelten
# Unterbefehle: (deutsch, englisch); in der Hilfe steht der Name der eingestellten Sprache zuerst, der andere in Klammern
BEFEHLE = {"start": ("start", "start"), "pruefen": ("pruefen", "check"), "schluessel": ("schluessel", "key"),
           "einrichten": ("einrichten", "setup"), "bericht": ("bericht", "report"), "taste": ("taste", "hotkey"),
           "verbinden": ("verbinden", "connect"), "bruecke": ("bruecke", "bridge"),
           "deinstallieren": ("deinstallieren", "uninstall"), "app": ("app", "app")}
EXIT_EINRICHTEN = einrichten.EXIT_EINRICHTEN  # 12: Einrichtung fehlt, die App fragt statt neu zu starten
EXIT_GRUND = einrichten.EXIT_GRUND  # 13: kann hier nicht laufen (Mikrofon, Administrator), die App zeigt den Grund und bleibt aus


def stufe_deutsch(name: str) -> str | None:
    """Name einer Stufe, deutsch oder englisch, als deutscher Name aus STUFEN (oder "alle"); None, wenn es sie nicht gibt."""
    n = str(name or "").strip().lower()
    if n in STUFEN:
        return n
    n = STUFEN_AUCH.get(n) or next((de for de, en in STUFEN_EN.items() if en == n), None)
    return n if n == "alle" or n in STUFEN else None


def stufe_name(stufe: str) -> str:
    """Die Stufe in der eingestellten Sprache, für Überschriften und Listen."""
    return STUFEN_EN.get(stufe, stufe) if texte_sprache() == "en" else stufe


def sag(text: str) -> None:
    try:
        print(text, flush=True)
    except (OSError, ValueError):  # niemand liest mehr mit (die App ist weg): Beenden muss trotzdem gehen
        pass


def _gross(name: str) -> str:
    """Programmname für Sätze: "notepad" -> "Notepad"."""
    return textmodul.programmname(name)


def schluessel_holen(name: str) -> str | None:
    import keyring
    return keyring.get_password("dirigent", name)


def schluessel_setzen(name: str, geheim=None, setzen=None) -> int:
    if name not in SCHLUESSEL:
        sag(T("kon.nur_schluessel", namen=", ".join(f"'{n}'" for n in SCHLUESSEL)))
        return 2
    try:
        wert = einrichten.schluessel_form((geheim or getpass.getpass)(T("kon.schluessel_eingeben", name=name)))
    except (EOFError, KeyboardInterrupt):
        wert = None
    if not wert:
        sag(T("kon.kein_schluessel_form"))
        return 1
    (setzen or einrichten.tresor_setzen)(name, wert)
    sag(T("kon.gespeichert", name=name))
    return 0


def schluessel_anleitung(k=None) -> str:
    """Der Satz, wenn der Anthropic-Schlüssel fehlt, in der eingestellten Sprache (bei jedem Aufruf neu, nie beim Import). Für
    das zweite Konto nennt er dessen Schlüssel."""
    if k is not None and einrichten.schluessel_name(k) == ZWEIT:
        return T("kon.konto_schluessel", name=konfigmodul.zweitkonto_name(texte_sprache()), zweit=ZWEIT).strip()
    return T("kon.anleitung")


def baue_klient(k):
    """Der Anthropic-Klient für den API-Weg und den Schwarm über die API; None, wenn im Tresor kein Schlüssel für das gewählte
    Konto liegt. Fehlt der des zweiten Kontos, nimmt er nie still den privaten."""
    import anthropic
    schluessel = schluessel_holen(einrichten.schluessel_name(k))
    return anthropic.Anthropic(api_key=schluessel, max_retries=2, timeout=90) if schluessel else None


def start_klient(k):
    """Beim Start: ohne Schlüssel geht es nur, wenn [gehirn] weg "abo" oder "lokal" ist (dann None); sonst SystemExit mit
    beiden Auswegen."""
    klient = baue_klient(k)
    if klient is None and k["gehirn"].get("weg", "api") not in ("abo", "lokal"):
        raise SystemExit(T("kon.start_ohne_schluessel") if einrichten.schluessel_name(k) != ZWEIT else schluessel_anleitung(k))
    return klient


def art_name(art: str) -> str:
    """Kennwort eines Ergebnisses ("fertig", "fehler" ...) für die Konsole; die App liest beide Sprachen (app.zustand)."""
    return T(f"kon.art.{art}") if f"kon.art.{art}" in TEXTE else art


def tasten_name(taste: str) -> str:
    """Name einer Taste ohne Artikel in der eingestellten Sprache ("rechte Umschalttaste" / "right Shift key")."""
    from . import windows as w
    return T(f"taste.{taste}") if f"taste.{taste}" in TEXTE else w.NAMEN.get(taste, str(taste).upper())


def in_seiner_sprache(behandle):
    """Ein Satz, eine Sprache: Was daraus sofort folgt (Blase, Antwort, Angebot, Auftrag), kommt in der Sprache, die für ihn gilt."""
    @functools.wraps(behandle)
    def satz(self, text: str, *a, **kw):
        with textmodul.in_sprache(self.satzsprache(text)):
            return behandle(self, text, *a, **kw)
    return satz


class ChipBuehne:
    """Die Bühne für den Schwarm: Die Status-Chips der Helfer ("Helfer 2", "liest ...") sind deutsch geschrieben; auf Englisch
    übersetzt sie diese Hülle (texte.uebersetze), alles andere geht unverändert durch."""

    def __init__(self, buehne):
        self._buehne = buehne

    def sende(self, befehl: dict) -> None:
        if befehl.get("art") == "chips" and texte_sprache() == "en":
            befehl = {**befehl, "chips": [{**c, "name": uebersetze(str(c.get("name", ""))), "text": uebersetze(str(c.get("text", "")))}
                                          if isinstance(c, dict) else c for c in befehl.get("chips") or []]}
        self._buehne.sende(befehl)

    def __getattr__(self, name):
        return getattr(self._buehne, name)


class Dirigent:
    """Verbindet Ohr, Weiche, Hirn, Hände, Augen, Bühne und Mund."""
    plan = None  # ein Ablauf, den er gerade durchspricht oder der auf das Ja wartet (erlaubnis.Plan)

    def __init__(self, k, tippen: bool = False, debug: bool = False):
        from . import ablage, bild, haften, uia, uia_text, windows as w
        from .apps import Verzeichnis
        from .augen import Augen
        from .buehne import Buehne
        from .freigabe import Freigabe
        from .hirn import Hirn
        from .kosten import Kostenbuch
        from .mund import Mund, Zeichenzaehler
        from .protokoll import Protokoll
        from .werkzeuge import Werkzeuge

        self.k, self.w, self.tippen = k, w, tippen
        from . import texte
        texte.setze(konfigmodul.sprache(k))  # [ohr] sprache: was er sagt und zeigt, und was die Erkennung hört
        # [pfoertner] zahlwoerter: ein Schalter für alle, die k.regeln halten (Augen, Werkzeuge, Schwarm); Vorgabe an
        k.regeln.schalter.zahlwoerter = konfigmodul.zahlwoerter_sperre(k)
        daten = konfigmodul.datenordner()
        self.protokoll = Protokoll(daten / f"protokoll-{time.strftime('%Y-%m')}.jsonl", echo=sag if debug else None)
        self.debug = debug
        self.klient = start_klient(k)  # None: ohne Schlüssel auf Abo oder lokal; API und Schwarm über die API sagen es dann
        if self.klient is None:
            sag(T("kon.ohne_api", weg=k["gehirn"]["weg"]))
        self.stopp = threading.Event()
        self.buehne = Buehne(True, self.protokoll, merkdatei=daten / "buehne3d.json")
        self.buehne.bei_neustart, self.buehne.bei_aus = self._buehne_neu, self._buehne_aus
        self.buehne.sende({"art": "tafel", "ton": konfigmodul.aussehen(k)})
        self.buehne.sende({"art": "zeiger", "an": (k.werte.get("buehne") or {}).get("zeiger") is not False})
        piper = daten / "piper" / f"{k['mund'].get('piper', 'de_DE-thorsten-high')}.onnx"
        self.mund = Mund(k["mund"]["stimme"], schluessel_holen("google"), Zeichenzaehler(daten / "zeichen.json", k["mund"]["zeichen_je_monat"]),
                         pegel=lambda v: self.buehne.sende({"art": "pegel", "wert": round(v, 2)}), an=k["mund"]["an"], piper_modell=piper,
                         sprache=texte.sprache)
        stimmen.anschliessen(self.mund, k)  # welche Stimme er gewählt hat, je Sprache, und wie schnell
        self._satz_sperre = threading.Lock()
        if k["tasten"]["sprechen"] not in w.SPRECHTASTEN:
            raise SystemExit(T("kon.taste_geht_nicht", taste=k["tasten"]["sprechen"]))
        self.sprechtaste = w.Sprechtaste(k["tasten"]["sprechen"])
        self.hand = w.Hand(k["tasten"]["sprechen"], k["tasten"]["stopp"], sprechtaste=self.sprechtaste)
        self.apps = Verzeichnis(k["seiten"])
        self.saetze: queue.Queue = queue.Queue()
        self.freigabe_post: queue.Queue = queue.Queue()
        self.freigabe = Freigabe(self.buehne, self.mund, self.freigabe_post, self.sprechtaste, self.stopp,
                                 k["freigabe"]["warten_s"], k["freigabe"]["bedenkzeit_s"], self.protokoll,
                                 tastenname=lambda: texte.tastenname(k["tasten"]["sprechen"]),
                                 esc=lambda: w.gedrueckt("esc"), countdown_s=k["freigabe"].get("countdown_s", 3),
                                 redet=lambda: self.ohr is not None and self.ohr.redet(),
                                 hallt=lambda: self.ohr is not None and self.ohr.hallt(), taub=lambda: self.ohr is not None and self.ohr.taub())
        dirigent = self

        class Haende:  # die echten Hände: windows.Hand plus UIA, Fenster und Programme
            lage_bei, lage_fokus, lage_vorn = staticmethod(uia.lage_bei), staticmethod(uia.lage_fokus), staticmethod(uia.lage_vorn)
            elemente, markierung = staticmethod(uia.elemente), staticmethod(uia.markierung)
            suche, feld_text = staticmethod(uia.suche), staticmethod(uia.feld_text)  # folge.py: Ziele beim Namen, und stimmt es danach?
            feld_spur, entwuerfe = staticmethod(uia.feld_spur), staticmethod(uia.entwuerfe)  # steht das Getippte noch da, wo er klicken will?
            fenster_text = staticmethod(uia_text.lies)  # der ganze Text des vorderen Fensters (Werkzeug dokument)
            terminal = staticmethod(uia.terminal)  # was im vorderen Terminal steht: Wartet es auf einen Befehl?
            menue_zu = staticmethod(w.menue_zu)  # steckt das vordere Fenster in einem Menü, kommt dort kein Buchstabe an
            ordner_bei = staticmethod(lambda x, y: w.explorer_pfad(w.wurzel(w.user32.WindowFromPoint(w.POINT(x, y)))))
            auswahl = staticmethod(lambda: w.explorer_auswahl(w.user32.GetForegroundWindow()))  # was Entf im Explorer träfe
            cursor, uebernommen, bereit, loslassen = self.hand.cursor, self.hand.uebernommen, self.hand.bereit, self.hand.loslassen
            welt = haften.Fensterwelt(w, uia, w.ABFRAGE.get(k["tasten"]["stopp"], 19))  # woran Marken haften und was der geführte Modus sieht
            maus_merken = self.hand.maus_merken  # Countdown und jede Handlung: eine Mausbewegung ab jetzt heisst "Der Nutzer hat die Maus"
            bewegt_vor = self.hand.bewegt_vor  # vor jeder Handlung: Bewegt er sie gerade, wartet der Dirigent
            bewege, klick, ziehe, rolle = self.hand.bewege, self.hand.klick, self.hand.ziehe, self.hand.rolle
            tippe, taste, halte = self.hand.tippe, self.hand.taste, self.hand.halte
            bild_rendern, bild_ablegen = staticmethod(bild.rendere), staticmethod(bild.in_zwischenablage)  # bild_einfuegen
            # Text über die Zwischenablage einfügen statt tippen (Werkzeug type, ab [gehirn] einfuegen_ab Zeichen)
            ablage_lesen, ablage_setzen = staticmethod(ablage.lies), staticmethod(ablage.setze_text)
            ablage_leeren, ablage_nummer = staticmethod(ablage.leere), staticmethod(ablage.nummer)
            ablage_setzen_reich = staticmethod(ablage.setze_reich)  # Text mit HTML oder RTF zurücklegen

            @staticmethod
            def fenster():
                return [f for f in w.alle_fenster(dirigent.buehne.pid | {__import__("os").getpid()} | uia.APP_PIDS)
                        if f.hwnd not in uia.EIGENE_HWNDS]

            @staticmethod
            def finde_fenster(teil):
                from .pfoertner import gesperrt
                t = teil.lower()
                kandidaten = [f for f in Haende.fenster() if (t in f.titel.lower() or t in f.prozess.lower())
                              and not gesperrt(f.prozess, f.titel, k.regeln)]
                return kandidaten[0] if kandidaten else None

            @staticmethod
            def platziere(f, platz):
                if not w.platziere(f.hwnd, platz):
                    raise OSError("Windows hat das Fenster nicht bewegt")

            monitore = staticmethod(w.monitore)  # Werkzeug ordne und fester Befehl "Ordne die Fenster ...": echte Pixel

            @staticmethod
            def setze_rechteck(f, ziel):
                return w.setze_rechteck(f.hwnd, *ziel)

            @staticmethod
            def auf_schirm(f, arbeit):  # Arbeitsbildschirm: neue und geholte Fenster dorthin
                if not w.auf_monitor(f.hwnd, arbeit):
                    raise OSError("Windows hat das Fenster nicht bewegt")

            @staticmethod
            def browser_oeffnen(f, url, neues_fenster):
                """Die Seite im Browser des Fensters f öffnen: als neues Fenster (--new-window, Chrome, Edge, Brave, Firefox)
                oder als Tab im zuletzt benutzten Fenster dieses Browsers. False, wenn der Pfad des Browsers fehlt."""
                import subprocess
                exe = w.programmpfad(f.hwnd)
                if not exe.lower().endswith(".exe"):
                    return False
                subprocess.Popen([exe, *(["--new-window"] if neues_fenster else []), url], close_fds=True)
                return True

            oeffne = self.apps.oeffne
            finde_ziel = self.apps.finde  # für den Pförtner: ist der Name eine gespeicherte Seite, welche Adresse

            @staticmethod
            def vorn_mitte():
                r = w.rahmen(w.user32.GetForegroundWindow())
                return ((r.left + r.right) // 2, (r.top + r.bottom) // 2) if r.right > r.left else None

            @staticmethod
            def vorn_merken():
                return w.user32.GetForegroundWindow()

            @staticmethod
            def arbeitsfenster(punkt=None):
                """Fenster unter dem Punkt der letzten Aktion oder das vordere: (hwnd, links, oben, rechts, unten) des sichtbaren
                Rahmens in echten Pixeln. None für eigene Fenster, die App, gesperrte, minimierte, den Desktop und Popups ohne Titel."""
                from .pfoertner import gesperrt
                hwnd = w.wurzel(w.user32.WindowFromPoint(w.POINT(*punkt))) if punkt else w.user32.GetForegroundWindow()
                if not hwnd or hwnd in uia.EIGENE_HWNDS or uia._pid(hwnd) in (uia.EIGENE_PIDS | uia.APP_PIDS):
                    return None
                titel = w.titel_von(hwnd)
                if not titel or titel == "Program Manager" or w.user32.IsIconic(hwnd) or gesperrt(w.prozess_von(hwnd), titel, k.regeln):
                    return None
                r = w.rahmen(hwnd)
                return (int(hwnd), r.left, r.top, r.right, r.bottom) if r.right - r.left > 40 and r.bottom - r.top > 30 else None

            @staticmethod
            def vorn_zurueck(hwnd):
                if hwnd and w.user32.GetForegroundWindow() != hwnd:
                    w.nach_vorn(hwnd)

            @staticmethod
            def webseite(url):
                import webbrowser
                webbrowser.open(url)

        self.haende = Haende()
        self.buehne.bei_pid = uia.EIGENE_PIDS.add  # die wirkliche Nummer meldet sie erst, wenn sie läuft
        uia.EIGENE_PIDS |= self.buehne.pid | {__import__("os").getpid()}
        app_pid = __import__("os").environ.get("DIRIGENT_APP_PID", "")
        if app_pid.isdigit():  # die Taskleisten-App (Menü "Ausschalten", "Beenden", Eintippen): dort darf Claude nie klicken oder tippen
            uia.APP_PIDS.add(int(app_pid))
        w.kernel32.SetConsoleTitleW("Morph läuft (nicht anfassen)")  # daran erkennt der Pförtner das Fenster, auch in Windows Terminal
        konsole = w.kernel32.GetConsoleWindow()  # in Windows Terminal ein verstecktes Fenster, dessen Besitzer das Terminal ist
        uia.EIGENE_HWNDS |= {h for h in (konsole, konsole and w.user32.GetAncestor(konsole, 3), konsole and w.wurzel(konsole)) if h}
        self.augen = Augen(lambda: w.alle_fenster(dirigent.buehne.pid | {__import__("os").getpid()}, ohne_titel=True), k.regeln, self.hand.cursor)
        from .koordinaten import bild_tokens
        self.augen.bild_tokens = bild_tokens(k["gehirn"].get("bild_tokens", 1600))
        self.augen.hell = self._helligkeit
        self.augen.wahl = lambda: konfigmodul.arbeitsschirm(self.k)  # [augen] bildschirm, jedes Mal frisch
        from .videomodus import Vorhang  # Videomodus: Figur in Aufnahmen sichtbar, nie auf Claudes Bildern
        self.vorhang = Vorhang(self.buehne, self.protokoll, weg=self._videomodus_weg)
        self.augen.vorhang, self.augen.vorzeigen = self.vorhang.fuer_foto, self.vorhang.mit_buehne
        if (k.werte.get("buehne") or {}).get("videomodus") is True:  # die Bühne startet noch: länger auf ihre Antwort warten
            threading.Thread(target=self.vorhang.beim_start, daemon=True).start()
            self.mund.stumm = konfigmodul.video_stumm(k)  # im Video keine Stimme, auch nach einem Neustart im Videomodus
        self.werkzeuge = Werkzeuge(self.haende, self.augen, self.buehne, self.mund, self.freigabe, k.regeln, self.protokoll,
                                   self.stopp, k["gehirn"]["bild_nach_aktion"])
        from .dauer import Dauerauftrag
        from .modelle import Modelle
        from .zettel import Merkzettel
        self.zettel = self.werkzeuge.zettel = Merkzettel(daten / "merkzettel.json", self.buehne.sende)
        self.werkzeuge.modelle = Modelle(daten / "modelle.json")
        self.zettel.melde()  # was von gestern noch steht; die Bühne hebt es auf, bis sie geladen ist
        self.dauer = self.werkzeuge.dauer = Dauerauftrag(lambda text: self.hirn.auftrag(text), self.stopp, self.zettel, self.protokoll,
                                                         daten / "langer_auftrag.json", k.werte.get("dauer"),
                                                         ausgegeben=lambda: self.kostenbuch.tag())  # auch, was Helfer kosten
        from .ablaeufe import Ablaeufe
        from .dokument import erlaubte_ordner
        from .ordner import Ordner
        self.ordner = self.werkzeuge.ordner = Ordner(daten, melde=self._ordner_gelesen, protokoll=self.protokoll)
        self.werkzeuge.dokument.wurzeln = lambda: erlaubte_ordner(self.k, self.ordner)
        self.ablaeufe = self.werkzeuge.ablaeufe = Ablaeufe(daten / "ablaeufe.json")
        from .gewohnheiten import Gewohnheiten
        self.gewohnheiten = self.werkzeuge.gewohnheiten = Gewohnheiten(daten / "gewohnheiten.json")
        from .chat import Chat
        self._chat = Chat(self)  # Verbinden mit einem Claude-Chat; der Dienst dafür startet erst in los()
        self._korrekturen = daten / "korrekturen.jsonl"
        self.aufnahme = None  # solange der Nutzer etwas vormacht: ablaeufe.Aufnahme
        self.dauer.grenzenlos = self._grenzenlos
        self.werkzeuge.beharrlich = lambda: self._grenzenlos() and self._auftrag_mit_taste is True and not self.chat.karten()  # verbunden: auch Harmloses nur mit Karte
        # Fragen, die dazugehören: am Schluss einer Erklärung, eine fehlende Angabe in einem Ablauf, "steht nicht im Ordner, soll ich trotzdem?"
        self.dauer.staerker, self.dauer.frage_erlaubt = self._staerker, lambda: (self.werkzeuge._unterricht or self._ablauf_laeuft or
                                                                                              self.werkzeuge.ablauf_gelesen or self.ordner.an_ist)
        self._ablauf_laeuft = False
        self.dauer.zeige_durchgang = lambda nr, usd: (setattr(self, "_kontingent", False), self.dauer.modus and self._persistent_zeigen(nr, usd))
        self.dauer.melde_warten = lambda s: (setattr(self, "_kontingent", True), self.blase(T("persistent.kontingent", min=round(s / 60))))
        self.dauer.melde_karte = lambda s: self.blase(T("dauer.auf_ja", min=max(1, round(s / 60))))
        self.werkzeuge.gerade.sende, self.werkzeuge.gerade.gruendlich = self.buehne.sende, self._denkt_gruendlich
        self.dauer.gerade, self.dauer.wird_lang, self.dauer.frage_nebenbei = self.werkzeuge.gerade, self._wird_lang, self._frage_nebenbei
        self.werkzeuge.hinweis = self.lang.erinnere
        ab = k["gehirn"].get("einfuegen_ab", 20)
        self.werkzeuge.einfuegen_ab = int(ab) if isinstance(ab, int) and not isinstance(ab, bool) else 20
        self.hirn = Hirn(self.klient, self.werkzeuge, k, Kostenbuch(daten / "kosten.json", *(k["kosten"][n] for n in ("je_auftrag", "je_tag", "je_monat"))),
                         self.protokoll, melde=lambda satz: self.buehne.sende({"art": "sage", "text": satz}))
        self.kostenbuch = self.hirn.kosten
        from .satzstrom import Satzstrom
        self.strom = self.hirn.strom = Satzstrom(self._claude_sagt)  # spricht, während Claude noch schreibt
        self._leise = False  # der Nutzer redete hinein: Der Auftrag endet ohne ein Wort, sein Satz kommt gleich danach dran
        self.werkzeuge.unterbrochen = self.leise_halt
        self.werkzeuge.hoert_zu = self.strom.hoert_zu = self.mund.warte = self.redet_er
        self.werkzeuge.redet_hinein, self.werkzeuge.claude_spricht = self.unterbrach, self.claude_spricht
        self.werkzeuge.zurufe, self.werkzeuge.eilig, self.werkzeuge.frage_weiter = self.alltag.zurufe, self.eilig, self.alltag.frage_weiter
        self.zettel.anschliessen(self.buehne, self.werkzeuge, self.dauer)
        self.werkzeuge.zuruf_da, self.werkzeuge.antwort_nr = self.alltag.zuruf_wartet, lambda: 0 if getattr(self.hirn, "ohne_teile", False) else self.strom.nr
        self.werkzeuge.denkwahl = self.denkwahl
        from .ohnemodi import OhneModi
        self._ohnemodi = self.werkzeuge.selbst = OhneModi(self, daten)  # Unterlagen, Abläufe am Sinn, zeigen oder tun: ohne einen Namen dafür zu kennen
        self.werkzeuge.taten.gedanke = lambda: self.strom._klar()  # was Claude vor dieser Handlung schrieb: der Grund für "Warum hast du das gemacht?"
        self._alte_stufe = self._versuch("denkstufe", lambda: self.grundstufe_pruefen(daten / "denkstufe.json"), 0)
        self._neues_opus = self._versuch("opus", lambda: self.opus_pruefen(daten / "opus.json"), False)
        self.wege = {"api": self.hirn}  # "abo" entsteht beim ersten Umschalten (startet den Werkzeug-Dienst für Claude Code)
        self.weg = "api"
        self.arbeit: threading.Thread | None = None
        self.ohr = None
        self.werkzeuge.einstellen = self.claude_stellt_um
        self.werkzeuge.gehirn = lambda: (self.k["gehirn"]["modell"], self.weg)  # mit Opus Countdown statt Karte, jedes Mal frisch
        # Karte statt Countdown: im Modus "Hör immer zu" und (countdown_nur_mit_taste) über das Weckwort
        self.werkzeuge.nur_karte = self.nur_karte
        self.werkzeuge.streng, self.werkzeuge.mit_taste = self.streng, lambda: self._auftrag_mit_taste is True
        self.werkzeuge.fremde = self.fremde
        if konfigmodul.ja_ohne_taste(k):  # "Morph, mach es trotzdem", solange am PC nichts läuft, was reden könnte
            from .ton import Horcher, windows_seite, windows_sitzungen
            self.freigabe.horcher = Horcher(windows_sitzungen, w.prozess_von_pid, lambda: self.haende.fenster(), lambda: uia.EIGENE_PIDS | uia.APP_PIDS, k.regeln.browser)
            self.freigabe.horcher.seite = windows_seite
            self.freigabe.weckname = self.weckname
            self.werkzeuge.ohne_taste = self.darf_ohne_taste
        self._auftrag_mit_taste = False  # kam der laufende Auftrag mit gehaltener Sprechtaste oder getippt? (auftrag setzt es)
        from .speicher import Waechter
        self.speicher = Waechter(self._entlaste, self._speicher_sagen, self.protokoll, eng=lambda: self.weg == "lokal" or bool(self._leiter and self._leiter.laeuft))
        self.speicher.start()
        self._leiter = None  # Browser-Schwarm, erst beim ersten Gebrauch gebaut (lädt dann Playwright)
        self.werkzeuge.schwarm = self.schwarm
        if debug:
            denken = lambda t: sag("  denkt: " + " ".join(t.split())[:600])  # noqa: E731
            self.hirn.denken = denken
            self._denken = denken
        from .figur import Figur
        self.figur = Figur(self.buehne.sende, taste=self.sprechtaste, auftrag=self.beschaeftigt, toent=self.mund.toent.is_set,
                           karte=lambda: self.freigabe.offen,
                           bereitet=lambda: self.mund.spricht.is_set() or bool(self.ohr and self.ohr.erkennt_taste.is_set()))
        self.figur.wartet = lambda: self.werkzeuge.fuehrung.wartet or self._ruht()  # der Nutzer ist dran oder das Kontingent leer: Die Figur ruht, statt zu rechnen
        self.mund.beim_sprechen = self._sprechzustand
        self.mund.bei_stumm = self._stumm_zeigen  # Videomodus: was er sagen würde, steht in der Sprechblase
        self.werkzeuge.fehler_zeigen = self._fehler_zeigen
        self.werkzeuge.bei_erster_aktion = self._stoppuhr_halt  # Stoppuhr: dieselbe Zahl wie bis_aktion_s im Protokoll
        self._stoppuhr = None
        from .markierung import Sammler
        self.umkreise = Sammler()  # Die Striche des Nutzers mit gehaltener Sprechtaste
        self.buehne.bei_umkreis = self.umkreise.dazu
        self.mausweg = w.Mausweg()
        if k["gehirn"].get("weg", "api") in ("abo", "lokal"):
            self.umschalten(k["gehirn"]["weg"])

    @property
    def chat(self):
        """Verbinden mit einem Claude-Chat (chat.py)."""
        if getattr(self, "_chat", None) is None:
            from .chat import Chat
            self._chat = Chat(self)
        return self._chat

    def einstellen(self, was: str, wert: str) -> str:
        """Modell, Weg, Konto oder Gründlichkeit umstellen; für feste Befehle und das Werkzeug `einstellung`. Gibt den Satz für den Nutzer."""
        if was == "konto":
            import anthropic
            from pathlib import Path
            zweit, name = konfigmodul.ZWEITKONTO, konfigmodul.ZWEITKONTO_NAME
            satzname = konfigmodul.zweitkonto_name(texte_sprache())
            schluessel = schluessel_holen(ZWEIT if wert == zweit else "anthropic")
            wechsel = self.k["gehirn"].get("konto", "privat") != wert
            if (wechsel or wert == zweit) and not schluessel and self.weg == "api":  # nie still auf dem anderen Konto weiterrechnen
                name_k = satzname if wert == zweit else T("konto.privat_name")
                sag(T("kon.konto_schluessel", name=name_k, zweit=ZWEIT if wert == zweit else "anthropic"))
                return T("konto.schluessel_fehlt", name=name_k)
            if wert == zweit and self.weg == "abo" and not (Path.home() / f".claude-{zweit}").exists():
                sag(T("kon.konto_anmelden", name=satzname, zweit=zweit))
                return T("konto.anmelden", name=satzname)
            self.k["gehirn"]["konto"] = wert
            if wechsel:
                self.abo_stand = None  # der Stand gehört zum anderen Konto
            # Ohne Schlüssel für dieses Konto gibt es keinen Klienten: Der alte gehörte zum anderen Konto. API und Schwarm über die
            # API sagen dann, dass er fehlt (api_bereit), statt still dort zu buchen.
            if schluessel or wechsel:
                self.klient = anthropic.Anthropic(api_key=schluessel, max_retries=2, timeout=90) if schluessel else None
                if "api" in getattr(self, "wege", {}):
                    self.wege["api"].klient = self.klient
            konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "gehirn", "konto", wert)
            self.protokoll.schreibe("einstellung", art="konto", wert=wert)
            getrennt = " " + T("chat.aus") if wechsel and self.chat.loesen() else ""  # der Chat gehört zum alten Konto
            self.vorwaermen()  # der vorgewärmte Claude Code gehört zum alten Konto: verwerfen, neuen starten
            return (T("konto.zweit", name=satzname) if wert == zweit else T("konto.privat")) + getrennt
        if was == "gruendlichkeit":  # "Denk gründlich" / "Denk schnell"; wirkt auf API (effort) und Abo (--effort)
            return self.denke(wert) + (T("denken.nicht_lokal") if self.weg == "lokal" else "")
        if was == "modell":
            # "Nimm Opus": das neueste, Opus 5.6. Über die API 5.5, denn von 5.6 kennt das Kostenbuch den Preis nicht
            self.k["gehirn"]["modell"] = {"opus": "claude-opus-5-5" if self.k["gehirn"].get("weg") == "api" else "claude-opus-5-6", "opus55": "claude-opus-5-5", "opus56": "claude-opus-5-6", "sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5",
                                        "fable": "claude-fable-5-2"}[wert]
            konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "gehirn", "modell", self.k["gehirn"]["modell"])
            self.protokoll.schreibe("einstellung", art="modell", wert=wert)
            self.vorwaermen()
            name = {"claude-opus-5-5": "Opus 5.5", "claude-opus-5-6": "Opus 5.6"}.get(self.k["gehirn"]["modell"], wert.capitalize())
            return T("modell", name=name) + (T("modell.fable") if wert == "fable" else "")
        from pathlib import Path
        from .abo import finde_claude
        if wert == "api" and not self.api_bereit():  # vor umschalten: sonst stünde weg = "api" in der Datei, und der nächste Start bräche ab
            sag("  " + schluessel_anleitung(self.k))
            return T({"abo": "weg.api_fehlt.abo", "lokal": "weg.api_fehlt.lokal"}.get(self.weg, "weg.api_fehlt.sonst"))
        zweit, name = konfigmodul.ZWEITKONTO, konfigmodul.ZWEITKONTO_NAME
        if wert == "abo" and self.k["gehirn"].get("konto") == zweit and not (Path.home() / f".claude-{zweit}").exists():
            sag(T("kon.konto_anmelden", name=konfigmodul.zweitkonto_name(texte_sprache()), zweit=zweit))
            return T("weg.zweit_abmeldet", name=konfigmodul.zweitkonto_name(texte_sprache()))
        if wert == "abo" and not finde_claude():
            sag(T("kon.claude_fehlt"))
            return T("weg.claude_fehlt")
        getrennt = " " + T("chat.aus") if wert != "abo" and self.chat.loesen() else ""  # mitwissen kann er nur über Claude Code
        self.umschalten(wert)
        return T(f"weg.{wert}") + getrennt

    # -- Wie gründlich er denkt (tempo.py) ------------------------------------------------------------------------------------
    _tiefe: tempo.Denktiefe | None = None
    _wahl: tempo.Wahl | None = None  # was für den laufenden Auftrag gilt

    @property
    def denktiefe(self) -> tempo.Denktiefe:
        if self._tiefe is None:
            self._tiefe = tempo.Denktiefe(lambda: self.k["gehirn"].get("gruendlichkeit"))
        return self._tiefe

    def _denkwahl_fuer(self, text: str) -> tempo.Wahl:
        from .modelle import meint_tafel
        da = [z[2] for z in getattr(getattr(self, "werkzeuge", None), "zeichnungen", ())]
        return self.denktiefe.waehle(text, steht_da=bool(da) and meint_tafel(text, da))

    def denkwahl(self) -> tempo.Wahl:
        """Die eine Stelle, die sagt, welche Denkstufe gilt; alle anderen fragen hier (tempo.wahl_fuer), jedes Mal frisch: "Schneller!" gilt auch mitten im
        Auftrag, und kommt ein persistenter Auftrag nicht voran, denkt er mehr (_staerker). Vor dem Satz: was ohne ihn gilt."""
        grund = self.k["gehirn"].get("gruendlichkeit")
        w = self._wahl or self.denktiefe.ohne_satz()
        if self.eilig():
            return tempo.Wahl("low", "eilig", w.art)
        if getattr(self, "_denken_vorher", None):
            return tempo.Wahl(tempo.hoeher(grund, w.stufe), "kommt nicht voran", w.art)
        return w

    def denke(self, wert: str, immer: bool = False) -> str:
        """"Denk mehr nach" gilt für das, woran er gerade ist, und fällt von selbst zurück. Nur "ab jetzt immer" hebt die Grundstufe; senken gilt gleich
        immer, denn das bremst nie. wert: eine Stufe, "+1", "-1" oder "normal". Gibt den Satz für den Nutzer."""
        from .weiche import STUFEN
        grund, gesagt = self.k["gehirn"].get("gruendlichkeit"), self.denktiefe.gilt()
        if wert == "normal":
            satz = T("denken.normal")
            if gesagt is None and tempo.rang(grund) > 0:  # für ihn heisst normal: so wie am Anfang
                self._grundstufe("low")
            self.denktiefe.aus()
            self.protokoll.schreibe("einstellung", art="gruendlichkeit", wert=self.k["gehirn"].get("gruendlichkeit"), dauer="normal")
            return satz
        if wert == "-1" and gesagt is not None and tempo.rang(gesagt) > tempo.rang(grund):  # nach "Effort auf Max" heisst weniger: wieder wie sonst, nicht Stufe 4
            return self.denke("normal")
        if wert in ("+1", "-1"):  # "Denk mehr nach": eine Stufe
            i = tempo.rang(gesagt or grund) + int(wert)
            if not 0 <= i < len(STUFEN):
                return T("denken.oben" if i > 0 else "denken.unten")
            wert = STUFEN[i]
        if tempo.rang(wert) > 0:
            self._eilig_bis = -1e9  # ein "Schneller!" von vorhin gilt nicht mehr
        if not immer and tempo.rang(wert) > tempo.rang(grund):
            self.denktiefe.sag(wert)
            self.protokoll.schreibe("einstellung", art="gruendlichkeit", wert=wert, dauer="jetzt")
            return T("denken.jetzt", stufe=tempo.rang(wert) + 1)
        self.denktiefe.aus()
        self._grundstufe(wert)
        self.protokoll.schreibe("einstellung", art="gruendlichkeit", wert=wert, dauer="immer")
        return T({"low": "denken.schnell", "medium": "denken.mittel", "high": "denken.gruendlich", "xhigh": "denken.extra", "max": "denken.max"}[wert])

    def _grundstufe(self, stufe: str) -> None:
        self.k["gehirn"]["gruendlichkeit"] = stufe
        konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "gehirn", "gruendlichkeit", stufe)
        self.vorwaermen()

    def grundstufe_pruefen(self, marke) -> int:
        """Einmal nach dem Update auf v9: Bis v8 merkte er sich jedes "Denk mehr nach" für immer, und niemand sah es. Steht noch so eine Stufe da, stellt er
        sie zurück und sagt es nach dem Start (los). Gibt ihre Nummer, sonst 0."""
        if marke.exists():
            return 0
        stufe = self.k["gehirn"].get("gruendlichkeit")
        try:
            marke.write_text('{"geprueft": true}', encoding="utf-8")
        except OSError:  # ohne Marke fragte er bei jedem Start nochmals: dann lieber nichts anfassen
            return 0
        if tempo.rang(stufe) == 0:
            return 0
        try:
            self._grundstufe("low")
        except OSError:  # die Datei liess sich nicht ändern: Bis zum nächsten Start gilt es trotzdem
            pass
        self.protokoll.schreibe("einstellung", art="gruendlichkeit", wert="low", dauer="immer", vorher=stufe)
        return tempo.rang(stufe) + 1

    def _alte_stufe_sagen(self) -> None:
        if stufe := getattr(self, "_alte_stufe", 0):
            self._alte_stufe = 0
            self.antwort(T("denken.zurueck", stufe=stufe))
        if getattr(self, "_neues_opus", False):
            self._neues_opus = False
            self.antwort(T("modell.neues_opus", davor=getattr(self, "_davor", "Opus 5.5")))

    def opus_pruefen(self, marke) -> bool:
        """Einmal nach dem Update auf v9: Wer "Nimm Opus" sagte und über das Abo geht, bekommt das neueste. True: umgestellt, das sagt er nach dem Start."""
        if marke.exists():
            return False
        try:
            marke.write_text('{"geprueft": true}', encoding="utf-8")
            davor = self.k["gehirn"].get("modell")
            wer = ("claude-opus-5-5",)
            if self.k["gehirn"].get("weg") != "abo" or davor not in wer:
                return False
            self._davor = {"claude-haiku-5-5": "Haiku", "claude-sonnet-5-5": "Sonnet"}.get(davor, "Opus 5.5")
            self.k["gehirn"]["modell"] = "claude-opus-5-6"
            konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "gehirn", "modell", "claude-opus-5-6")
        except OSError:  # wie oben: lieber nichts anfassen, als bei jedem Start zu fragen
            return self.k["gehirn"]["modell"] == "claude-opus-5-6"
        self.protokoll.schreibe("einstellung", art="modell", wert="opus56", vorher=getattr(self, "_davor", ""))
        return True

    def _alte_app_sagen(self) -> None:
        """Nach einer neuen Fassung läuft die App in der Taskleiste noch mit der alten: Ihr fehlen Menüpunkte, und "Starte dich neu" hält sie für einen Absturz."""
        umgebung = __import__("os").environ
        if umgebung.get("DIRIGENT_APP_PID", "").isdigit():
            from .app import fassung
            if (hier := fassung()) and umgebung.get("DIRIGENT_APP_FASSUNG") != hier:
                self.antwort(T("app.alt"))

    _dauert_gesagt, _auftrag_seit = True, 0.0

    def dauert_pruefen(self) -> None:
        """Überlegt er lange, ohne dass man etwas sieht oder hört, sagt die Blase einmal je Auftrag, warum. Läuft in der Tastenschleife."""
        if self._dauert_gesagt or not self.beschaeftigt():
            return
        w, jetzt = self.werkzeuge, time.monotonic()
        if jetzt - max(self._auftrag_seit, w.runde_ende) < tempo.LANGE_S or w.mitten or self.stopp.is_set() or self.mund.spricht.is_set() \
                or getattr(self.freigabe, "offen", False) or w.fuehrung.wartet or self._ruht():
            return
        self._dauert_gesagt = True
        schluessel, werte = tempo.blase(str(getattr(self.hirn, "phase", "") or ""), None if self.weg == "lokal" else self.denkwahl().stufe)
        self.protokoll.schreibe("dauert", was=schluessel.rpartition(".")[2], sekunden=round(jetzt - self._auftrag_seit, 1))
        self.blase(T(schluessel, **werte))

    def vergleiche(self) -> str:
        """"Vergleich deine Modelle" (vergleich.py), im Faden des Auftrags: "Stopp" bricht ab, und was gemessen ist, steht trotzdem da."""
        if self.weg != "abo":
            return T("vergleich.nur_abo")
        from . import vergleich as v
        from .abo import AboHirn
        n = sum(1 for r in v.REIHEN for a in v.AUFGABEN if r[1] == "low" or a.art in v.SCHWER) * v.DURCHGAENGE
        self.antwort(T("vergleich.los", n=n, min=round(n * (v.BEREIT_S + 8) / 60)))
        self.wege["abo"].verwerfen()  # sein wartender Claude Code nähme nur Speicher weg
        w, grund = self.werkzeuge, T("angehalten")
        jpeg = w.neues_bild()
        try:
            werte = v.messen(self.k, konfigmodul.datenordner(), self.stopp, jpeg, w.abbild, lambda *a: AboHirn(*a, claude=self.wege["abo"].claude), texte_sprache(),
                             melde=lambda nr, von: self.blase(T("vergleich.stand", nr=nr, von=von)))
        except Exception as e:  # nicht angemeldet, Kontingent leer, Claude Code fehlt
            werte, grund = [], uebersetze(str(e))
        if not werte:
            return T("vergleich.keine_werte", grund=grund)
        for x in werte:
            self.protokoll.schreibe("vergleich", modell=x.modell, stufe=x.stufe, art=x.art, bis_aktion_s=x.bis_s, sekunden=x.ganz_s, gegenwert_usd=round(x.gegenwert, 5), gut=x.gut)
        zeilen = v.tabelle(werte, T("vergleich.kopf").split("|"))
        for z in zeilen:
            sag("  " + "  ".join(f"{s:<13}" for s in z))
        try:
            w._w_zeichne([{"form": "tafel", "text": T("vergleich.titel")}, {"form": "tabelle", "zeilen": zeilen}], dauer_s=600)
        except Exception as e:  # die Zahlen stehen im Fenster und im Protokoll
            self.protokoll.schreibe("fehler_zeichnen", grund=repr(e)[:200])
        teile = [T(f"vergleich.teil.{a}", name=b[0], s=f"{b[1]:.1f}") for a in v.ARTEN if (b := v.bestes(werte, a))]
        return T("vergleich.satz", teile=", ".join(teile), n=len(werte)) if teile else T("vergleich.ohne_sieger", n=len(werte))

    def dauert_angesagt(self) -> None:
        """Ein anderer hat für diesen Auftrag schon gesagt, dass es dauert und was er vorhat: Nur einer redet, der Hinweis nach acht Sekunden schweigt."""
        self._dauert_gesagt = True

    def _tempo_ende(self) -> None:
        self.denktiefe.fertig()
        self._wahl, self._dauert_gesagt = None, True

    def claude_stellt_um(self, was: str, wert: str) -> str:
        """Für das Werkzeug `einstellung`: umstellen wie mit den festen Befehlen, und der Nutzer sieht es. Auf die bezahlte API sagt er
        es ausserdem laut (im Videomodus nur in der Blase) und nochmals am Ende des Auftrags."""
        if was == "satz":
            from .weiche import verstehe
            if self.chat.vom_chat:
                return "Abgelehnt: Das stellt nur der Nutzer selbst um, nicht ein Chat."
            if (b := verstehe(wert)).art == "videomodus" and self._darf_gleich(stufe := self.alltag._stufe(b)):  # gilt sofort, auch für den Rest dieses Auftrags
                self.protokoll.schreibe("claude_umgestellt", was="satz", wert=wert, stufe=stufe, weg=self.weg)
                satz = self.videomodus_jetzt(b.teile[0] == "an")
                return satz if satz == T("video.geht_nicht") else f"Schon geschehen, der Nutzer liest gerade: «{satz}» War das alles, antworten Sie nur mit OK."
            self._danach = [*self._danach, wert]
            return "Das Programm stellt es gleich nach diesem Auftrag um und sagt es dem Nutzer selbst. War das alles, antworten Sie nur mit OK, ohne Erklärung und ohne Frage."
        vorher = self.weg
        satz = self.einstellen(was, wert)
        sag(T("claude.umgestellt", satz=satz))
        if was == "weg" and self.weg == "api" and vorher != "api":
            self._api_hinweis = True
            self.blase(T("claude.api"))
            self.mund.sage(T("claude.api"))
        else:
            self.blase(T("claude.umgestellt", satz=satz))
        self.protokoll.schreibe("claude_umgestellt", was=was, wert=wert, weg=self.weg)
        return satz

    _danach: list = []

    def _darf_gleich(self, stufe: str) -> bool:
        """Darf Claude das ohne Rückfrage umstellen? Was keine Taste braucht immer, eine Einstellung nur in einem Auftrag, der mit der Taste kam."""
        return not stufe or stufe == "einstellung" and self._auftrag_mit_taste

    def _danach_umstellen(self) -> None:
        """Was Claude auf Wunsch umstellt (werkzeuge.UMSTELLEN), nach dem Auftrag und durch das Programm. Kam der Auftrag mit der Taste, geschieht
        es gleich; sonst, und immer wenn es ihm mehr Rechte gibt, fragt das Programm: Ein Text am Bildschirm könnte Claude dazu gebracht haben."""
        from .weiche import verstehe
        saetze, self._danach = list(dict.fromkeys(self._danach)), []
        fragen = []
        for satz in saetze:
            b = verstehe(satz)
            stufe = self.alltag._stufe(b)
            self.protokoll.schreibe("claude_umgestellt", was="satz", wert=satz, stufe=stufe, weg=self.weg)
            if self._darf_gleich(stufe):
                self.fest(b)
            else:
                fragen.append(satz)
        if fragen:  # nur eine Frage auf einmal
            from .werkzeuge import UMSTELLEN
            satz = UMSTELLEN[fragen[0]] if texte_sprache() == "en" else fragen[0]
            self.alltag._biete(satz, T("angebot.umstellen", satz=satz))

    def api_bereit(self) -> bool:
        """Gibt es einen API-Schlüssel? Fehlte er beim Start (Abo oder lokal), wird jedes Mal noch einmal im Tresor
        nachgesehen: Mit "uv run morph schluessel anthropic" abgelegt, gilt er ohne Neustart."""
        if self.klient is None:
            try:
                self.klient = baue_klient(self.k)
            except Exception as e:  # Tresor nicht lesbar: wie kein Schlüssel, der Grund steht im Protokoll
                self.protokoll.schreibe("fehler_schluessel", grund=repr(e)[:200])
            if self.klient is not None and "api" in getattr(self, "wege", {}):
                self.wege["api"].klient = self.klient
        return self.klient is not None

    def umschalten(self, ziel: str) -> None:
        if ziel == "abo" and "abo" not in self.wege:
            from .abo import AboHirn
            self.wege["abo"] = AboHirn(self.werkzeuge, self.k, self.protokoll, konfigmodul.datenordner(),
                                       melde=lambda satz: self.buehne.sende({"art": "sage", "text": satz}))
            self.wege["abo"].denken = getattr(self, "_denken", None)
            self.wege["abo"].strom, self.wege["abo"].kontingent = self.strom, self._kontingent_merken
        if ziel == "lokal" and "lokal" not in self.wege:
            from .lokal import LokalHirn
            self.wege["lokal"] = LokalHirn(self.werkzeuge, self.k, self.protokoll,
                                           melde=lambda satz: self.buehne.sende({"art": "sage", "text": satz}))
        alt = self.hirn
        self.weg, self.hirn = ziel, self.wege[ziel]
        self.k["gehirn"]["weg"] = ziel  # "Nimm Opus" meint je nach Weg ein anderes
        self.hirn.verlauf = alt.verlauf  # der Zusammenhang wandert mit
        konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "gehirn", "weg", ziel)
        self.protokoll.schreibe("weg", ziel=ziel)
        if ziel != "abo" and "abo" in self.wege:
            self.wege["abo"].verwerfen()  # ein wartender Claude Code ohne Abo-Weg ist nur Ballast
        if ziel != "lokal" and "lokal" in self.wege:  # sonst bliebe es noch 15 Minuten auf der Grafikkarte
            threading.Thread(target=self.wege["lokal"].entlade, daemon=True).start()
        self.vorwaermen()

    _eilig_bis = -1e9

    def eilig(self) -> bool:
        return time.monotonic() < self._eilig_bis

    def beeil_dich(self) -> None:
        """"Schneller!": Eine Weile denkt er so wenig nach wie möglich. Der laufende Auftrag erfährt es mit dem nächsten Ergebnis (alltag.zurufe)."""
        self._eilig_bis = time.monotonic() + EILIG_S
        self.denktiefe.aus()  # "Denk mehr nach" von vorhin gilt nicht mehr
        self.protokoll.schreibe("eilig")
        if not self.beschaeftigt():
            self.vorwaermen()  # der wartende Claude Code dächte noch lange nach

        def vorbei():
            if not self.eilig() and not self.beschaeftigt():
                self.vorwaermen()
        uhr = threading.Timer(EILIG_S + 1, vorbei)
        uhr.daemon = True
        uhr.start()

    def vorwaermen(self) -> None:
        """Auf dem Abo-Weg: den nächsten Claude Code schon jetzt starten (im Hintergrund; ob das Warten wirklich nichts vom
        Kontingent braucht, ist am PC noch zu prüfen, siehe abo.py).
        Nach dem Start, nach jedem Auftrag und nach einem Wechsel von Modell, Konto oder Gründlichkeit."""
        if getattr(self, "weg", "api") != "abo" or "abo" not in getattr(self, "wege", {}):
            return
        if not self._speicher_gut():  # knapper Speicher: lieber einen Moment warten als einen Claude Code auf Vorrat
            return
        hirn = self.wege["abo"]

        def los():
            try:
                hirn.vorwaermen()
                if self._voraus_an() and hasattr(hirn, "voraus"):  # dazu einen zweiten; erst, wenn der erste geladen ist, damit er ihn nicht bremst
                    time.sleep(max(hirn.laedt_noch_s(), 0.0))
                    if self.weg == "abo" and self._speicher_gut() and not self.beschaeftigt():
                        hirn.vorwaermen(reserve=True)
            except Exception as e:  # Vorwärmen ist nur Tempo: ein Fehler darf nie etwas anderes aufhalten
                self.protokoll.schreibe("vorwaermen_fehler", grund=repr(e)[:200])
        threading.Thread(target=los, daemon=True).start()

    def _speicher_gut(self) -> bool:
        return getattr(getattr(getattr(self, "speicher", None), "letzte", None), "ram", "gut") == "gut"

    # -- Vorausdenken (voraus.py): Claude liest schon, während der Nutzer noch spricht --------------------------------------
    def _voraus_an(self) -> bool:
        return self.k["gehirn"].get("vorausdenken", True) is not False

    def voraus_moeglich(self) -> bool:
        """Vom Ohr gefragt, während jemand spricht. Nur auf dem Abo, wenn gerade nichts läuft und der Satz ein gewöhnlicher Auftrag werden kann."""
        hirn = getattr(self, "wege", {}).get("abo") if getattr(self, "weg", "") == "abo" else None
        if hirn is None or not self._voraus_an() or not hirn.voraus_bereit() or self.beschaeftigt() or getattr(self, "_beendet", False):
            return False
        return not (self.freigabe.offen or self.plan is not None or getattr(self, "aufnahme", None) is not None or self.umkreise.hat() or self.persistent()
                    or self.chat.karten() or not self._speicher_gut())

    def voraus(self, nr=None) -> bool:
        """Der Satz gilt sicher ihm, und jemand spricht noch: Claude bekommt schon alles ausser dem Satz. Kehrt sofort zurück."""
        if not self.voraus_moeglich():
            return False
        threading.Thread(target=self.wege["abo"].voraus, daemon=True).start()
        return True

    def voraus_weg(self, grund: str) -> None:
        if (hirn := getattr(self, "wege", {}).get("abo")) is not None and hasattr(hirn, "voraus_weg"):
            hirn.voraus_weg(grund)


    # -- Schwarm: Helfer, die gleichzeitig im Browser arbeiten (dirigent/schwarm.py) --------------------------------------
    def leiter(self):
        if self._leiter is None:
            from .schwarm import Leiter
            self._leiter = Leiter(lambda: self.klient, self.k, self.kostenbuch, self.k.regeln, self.stopp, self.protokoll,
                                  fragen=self._schwarm_frage, buehne=ChipBuehne(self.buehne), schirme=self._schirme,
                                  platzieren=self._helfer_hinlegen, ansage=self._schwarm_ansage, cli=self._schwarm_cli,
                                  gemini=self._gemini_adapter, fester_schirm=self.werkzeuge.fester_schirm)
            self._leiter.wo = self._wo_steht
        return self._leiter

    def _helligkeit(self, a, werte: list[int]) -> None:
        """Nach jedem Foto: wie hell es wo ist, nur Zahlen. Nur vom Bildschirm, auf dem die Bühne gerade liegt."""
        liegt = getattr(getattr(self, "werkzeuge", None), "_liegt", None)
        if liegt is None or tuple(liegt[:2]) == (a.links, a.oben):
            self.buehne.sende({"art": "helligkeit", "breite": 16, "hoehe": 9, "werte": werte})

    def _wo_steht(self, hwnd):
        """Der sichtbare Rahmen eines Fensters in echten Pixeln, None: zu oder minimiert."""
        u = self.w.user32
        if not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd):
            return None
        r = self.w.rahmen(hwnd)
        return r.left, r.top, r.right, r.bottom

    def _entlaste(self, stufe: str, m) -> None:
        """Vom Speicher-Wächter, in dessen Faden: hergeben, was gerade niemand braucht; wird es voll, auch den letzten Helfer."""
        lokal, abo = self.wege.get("lokal"), self.wege.get("abo")
        if lokal is not None and (self.weg != "lokal" or (m.ram == "voll" and not self.beschaeftigt())):  # das gewählte Modell füllt die Karte selbst
            lokal.entlade()
        if m.ram == "gut":  # nur die Grafikkarte ist voll
            return
        if abo is not None:
            abo.verwerfen()
        if self._leiter is not None and not self._leiter.aufraeumen() and stufe == "voll":
            self._leiter.weniger()

    def _speicher_sagen(self, stufe: str, m) -> None:
        frei = f"{min(x for x in (m.ram_frei, m.zusage_frei) if x is not None):.1f}"
        self.blase(T("speicher.voll" if stufe == "voll" else "speicher.knapp", frei=frei))
        sag(T("speicher.voll" if stufe == "voll" else "speicher.knapp", frei=frei))

    @property
    def alltag(self):
        """Vorgemerkte Sätze, Angebote ("ja" statt alles nochmals), Rückfragen und Fragen nach Morph selbst (alltag.py), erst beim ersten Gebrauch gebaut."""
        if getattr(self, "_alltag", None) is None:
            from .alltag import Alltag
            self._alltag = Alltag(self)
        return self._alltag

    @property
    def nochmal(self):
        """"Mach das nochmal", "Wie vorhin" (nochmal.py)."""
        from .nochmal import Nochmal
        return getattr(getattr(self, "werkzeuge", None), "nochmal", None) or Nochmal()

    @property
    def ohnemodi(self):
        if getattr(self, "_ohnemodi", None) is None:
            from .ohnemodi import OhneModi
            self._ohnemodi = OhneModi(self)
        return self._ohnemodi

    @property
    def lang(self):
        """Lange Aufträge, von selbst erkannt, und "Bleib dran" (lang.py)."""
        if getattr(self, "_lang", None) is None:
            from .lang import Lang
            self._lang = Lang(self)
        return self._lang

    def dauert_es(self, satz: str) -> None:
        """Er sagt in einem halben Satz, dass es dauert und was er vorhat, einmal je Auftrag. Danach schweigt jeder andere Hinweis darauf."""
        self.werkzeuge.gerade.angekuendigt = True
        getattr(self, "dauert_angesagt", lambda: None)()  # tempo.py
        if satz:
            self._sprich(satz)

    def _denkt_gruendlich(self) -> bool:
        """Denkt er gerade gründlicher als sonst? Dann steht es unter der Figur, statt dass man rätselt, warum es dauert."""
        stufe = None if self.weg == "lokal" else self.denkwahl().stufe
        return tempo.rang(stufe) > min(tempo.rang(self.k["gehirn"].get("gruendlichkeit")), tempo.rang("medium"))

    def _wird_lang(self) -> None:
        """Vom Werkzeug `stand`: der erste Plan. Hat Claude davor selbst gesagt, was er vorhat, gilt sein Satz."""
        stand, strom = self.dauer.stand, getattr(self, "strom", None)
        satz = strom.vorweg() if strom is not None else ""
        self.dauert_es(satz or ("" if strom is not None and strom.schon else T("lang.los", n=len(stand.offen) + len(stand.erledigt), was=stand.offen[0].rstrip("."))))

    def _frage_nebenbei(self, frage: str, vorauswahl: str) -> None:
        self.alltag.nebenbei(T("lang.frage", frage=frage, vorauswahl=vorauswahl.rstrip(".")) if vorauswahl else self.lang.ungesagt(frage))

    def speicher_satz(self) -> str:
        """Fester Befehl "Wie viel Speicher ist frei?"."""
        from .speicher import eigener_verbrauch, messe
        m, ich = messe(), eigener_verbrauch()
        if m.ram_frei is None:
            return T("speicher.unbekannt")
        satz = T("speicher.ram", frei=f"{m.ram_frei:.1f}", ganz=f"{m.ram_ganz:.0f}")
        if m.vram_frei is not None:
            satz += " " + T("speicher.vram", frei=f"{m.vram_frei:.1f}", ganz=f"{m.vram_ganz:.0f}")
        return satz + (" " + T("speicher.ich", gb=f"{ich:.1f}") if ich else "")

    def _schwarm_ohne_schluessel(self) -> str | None:
        """Der Schwarm über die API braucht den Schlüssel: der Satz dazu, bevor ein Chromium startet; sonst None."""
        from .schwarm import WEGE
        roh = self.k.werte.get("schwarm") or {}
        weg = roh.get("weg", "api") if isinstance(roh, dict) else "api"
        if (weg if weg in WEGE else "api") != "api" or self.api_bereit():
            return None
        from .abo import finde_claude
        if self.weg == "abo" and finde_claude():  # er arbeitet ohnehin mit dem Abo: dann die Helfer auch, statt gar nicht zu starten
            self.schwarm_weg("abo")
            self.blase(T("schwarm.nimmt_abo"))
            sag("  " + T("schwarm.nimmt_abo"))
            return None
        sag("  " + schluessel_anleitung(self.k) + T("kon.schwarm_ohne"))
        return T("schwarm.kein_schluessel")

    def schwarm(self, auftrag: str, helfer: int = 4) -> str:
        """Für das Werkzeug `schwarm`. Der Schwarm denkt auf dem Weg aus [schwarm] weg (API, Abo oder Gemini), unabhängig
        davon, wie der Dirigent selbst gerade denkt."""
        fehlt = self._schwarm_ohne_schluessel()
        if fehlt:
            return fehlt
        if self.weg != "api":
            self.kostenbuch.neuer_auftrag()  # Abo und lokal buchen nichts: die Grenze je Auftrag gilt dann für den Schwarm allein
        e = self.leiter().los(auftrag, helfer)
        sag(T("kon.schwarm_ergebnis", art=art_name(e.art), n=len(e.teile), s=e.sekunden, usd=f"{e.usd:.3f}"))
        return e.fuer_claude()

    def _schwarm_frage(self, aktion: str, ziel: str, inhalt: str, warten: bool = False) -> bool:
        """Freigabe für einen Helfer, aus seinem Faden; der Leiter sorgt dafür, dass nur eine Karte offen ist. Solange der Nutzer da ist, ein
        Countdown von 1 Sekunde mit jedem Modell: abbrechen mit Escape, Sprechtaste oder Pause. Die Maus bricht nichts ab, die Helfer brauchen
        sie nicht. Sonst wartet die Karte: wenn er zwei Minuten nichts mit Taste gesagt oder getippt hat und immer, wenn sie auch am PC
        warten würde (nur_karte: "Hör immer zu", Weckwort, langer Auftrag, verbundener Chat). warten: Löschen, Installieren und Adressen mit
        Zusätzen warten immer auf sein Ja, auch bei Helfern.
        Aktion und Grund des Pförtners kommen deutsch aus dem Schwarm (texte.karte); beim Tippen ist der Inhalt der Text selbst."""
        import re
        from .texte import karte
        was, wo = re.sub(r"^Helfer \d+: ", "", aktion), "helfer"
        aktion, inhalt = karte(aktion, "", inhalt) if not was.startswith("Tippen") else (karte(aktion, inhalt)[0], inhalt)
        dauer = getattr(self, "dauer", None)
        if dauer is not None and dauer.schon_nein(was, wo):  # langer Auftrag: Ein Nein gilt bis zum Schluss, für alle Helfer
            return False
        if warten or self.nur_karte() or not self._anwesend():
            ja = self.freigabe.frage(aktion, ziel, inhalt)
            if ja:  # ein Ja gibt es nur mit Taste oder getippt: Er ist da, die nächsten Schritte brauchen keine Karte
                self._zuletzt_da = time.monotonic()
        else:
            ja = self.freigabe.countdown(aktion, ziel, inhalt, lambda: False, sekunden=SCHWARM_COUNTDOWN_S)
        if not ja and (wunsch := getattr(self.freigabe, "wunsch", "")):  # "Nein, nimm den anderen": der Helfer kann nicht fragen, danach macht es Morph
            self.alltag.vormerken(wunsch, True)
        if not ja and dauer is not None:
            dauer.nein(was, wo, getattr(self.freigabe, "grund", "") or "nein")
        self.hand.loslassen()
        return ja

    def _schwarm_cli(self):
        """Für den Schwarm übers Abo: Claude Code, Datenordner, Konto (wie der Abo-Weg des Dirigenten)."""
        from .abo import finde_claude
        return finde_claude(), konfigmodul.datenordner(), self.k["gehirn"].get("konto", "privat")

    @staticmethod
    def _gemini_adapter(modell: str):
        from .schwarm_gemini import GeminiAdapter
        schluessel = schluessel_holen("gemini")
        if not schluessel:
            raise OSError("Kein Gemini-Schlüssel")
        return GeminiAdapter(schluessel, modell)

    def schwarm_weg(self, weg: str) -> str:
        """Fester Befehl "Schwarm übers Abo" / "über die API" / "mit Gemini" / "mit Antigravity". Gibt den Satz für den Nutzer."""
        from .schwarm import AGY_SATZ
        if weg == "agy":
            return AGY_SATZ
        if weg == "abo":
            from .abo import finde_claude
            if not finde_claude():
                return T("schwarm.weg.claude_fehlt")
        if weg == "api" and not self.api_bereit():
            sag("  " + schluessel_anleitung(self.k))
            return T("schwarm.weg.api_fehlt")
        if weg == "gemini":
            import importlib.util
            if importlib.util.find_spec("google") is None or importlib.util.find_spec("google.genai") is None:
                from .app import installierte_extras, sync_befehl
                sag(T("kon.gemini_paket", befehl=" ".join(sync_befehl("uv", sorted(set(installierte_extras()) | {"gemini"})))))
                return T("schwarm.weg.gemini_paket")
            if not schluessel_holen("gemini"):
                sag(T("kon.gemini_schluessel"))
                return T("schwarm.weg.gemini_schluessel")
        self.k.werte.setdefault("schwarm", {})["weg"] = weg
        if not konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "schwarm", "weg", weg):
            sag(T("kon.tabelle_fehlt", tabelle="schwarm"))
        self.protokoll.schreibe("einstellung", art="schwarm_weg", wert=weg)
        return T(f"schwarm.weg.{weg}")

    def schwarm_modell(self, name: str) -> str:
        """Fester Befehl "Schwarm mit Haiku" / "mit Sonnet" / "mit Opus": womit die Helfer denken, gemerkt in [schwarm] modell.
        Zerlegen und Zusammenfassen bleiben beim Hauptmodell. Gibt den Satz für den Nutzer."""
        from .schwarm import MODELL_NAMEN, betrag, deckel_fuer, runden_fuer
        modell = MODELL_NAMEN[name]
        self.k.werte.setdefault("schwarm", {})["modell"] = modell
        if not konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "schwarm", "modell", modell):
            sag(T("kon.tabelle_fehlt", tabelle="schwarm"))
        self.protokoll.schreibe("einstellung", art="schwarm_modell", wert=modell)
        satz = T("schwarm.modell", name=name.capitalize())
        teil = self.k.werte.get("schwarm") or {}
        weg = teil.get("weg", "api") if isinstance(teil, dict) else "api"
        if weg == "api":
            l = self._leiter
            deckel = l.einstellung["deckel"] if l is not None and hasattr(l, "einstellung") else deckel_fuer(modell, teil.get("je_helfer", "auto"))
            r = runden_fuer(modell, deckel)
            satz += T("schwarm.modell_deckel", betrag=uebersetze(betrag(deckel)),
                      reicht=uebersetze("alle 20" if r >= 20 else f"etwa {r}"))
        return satz

    def zahlwoerter(self, an: bool) -> str:
        """Fester Befehl "Zahlwörter-Sperre an" / "aus", auch im Menü der App; gemerkt in
        [pfoertner] zahlwoerter. Gilt sofort für Pförtner, Bilder und Werkzeuge. Banken, Zahlungsdienste und Felder für
        Karten, Konten und Passwörter bleiben immer gesperrt, die Helfer des Schwarms sperren Zahlwörter immer."""
        self.k.regeln.schalter.zahlwoerter = an
        self.k.werte.setdefault("pfoertner", {})["zahlwoerter"] = an
        if not konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "pfoertner", "zahlwoerter", an):
            sag(T("kon.tabelle_fehlt", tabelle="pfoertner"))
        self.protokoll.schreibe("einstellung", art="zahlwoerter", wert=an)
        return T("zahlwoerter.an" if an else "zahlwoerter.aus")

    def _schwarm_ansage(self, satz: str) -> None:
        satz = uebersetze(satz)  # die Sätze des Schwarms sind deutsch; auf Englisch über die Vorlagen in texte.py
        sag(f"  · {satz}")
        self.blase(satz)
        self.mund.sage(satz)

    def _schirme(self):
        """Bildschirme mit Arbeitsfläche (echte Pixel), wo die Maus jetzt ist und die Windows-Skalierung."""
        try:
            skala = self.w.user32.GetDpiForSystem() / 96
        except Exception:
            skala = 1.0
        return self.w.monitore(), self.hand.cursor(), skala

    def _helfer_hinlegen(self, nr: int, marke: str, ziel) -> int | None:
        """Sucht das Chromium-Fenster des Helfers an seinem Titel (höchstens 3 s) und legt es in echten Pixeln an seinen Platz,
        oben in der Reihenfolge, ohne Ihnen den Fokus zu nehmen. Soll und Ist stehen im Protokoll."""
        ende = time.monotonic() + 3
        while time.monotonic() < ende and not self.stopp.is_set():
            f = next((f for f in self.w.alle_fenster() if marke in f.titel), None)
            if f is not None:
                ist = self.w.setze_rechteck(f.hwnd, *ziel)
                self.protokoll.schreibe("schwarm_platz", nr=nr, soll=list(ziel), ist=list(ist))
                return f.hwnd
            time.sleep(0.1)
        self.protokoll.schreibe("schwarm_platz", nr=nr, soll=list(ziel), fehler="Fenster nicht gefunden")
        return None

    # -- Zustände ------------------------------------------------------------------------------------------------------
    def antwort(self, satz: str) -> None:
        """Antwort eines festen Befehls: Blase, Stimme und Fenster. "Spricht" zeigt die Figur erst, wenn Ton kommt."""
        self._fest_zeile = True
        satz = uebersetze(satz)  # Sätze aus Modulen ohne Sprache (Schwarm) auf Englisch; was T schon übersetzt hat, bleibt
        sag(T("kon.fest", satz=satz))
        self._sprich(satz)

    def _zeig_nur(self, satz: str) -> None:
        """Wie antwort, ohne Stimme: für das, was man ohnehin gleich sieht (ein Programm geht auf oder zu)."""
        self._fest_zeile = True
        sag(T("kon.fest", satz=satz))
        self.blase(satz)

    def _sprich(self, text: str) -> None:
        """Stimme und Sprechblase zusammen: Jeder Satz erscheint, wenn er zu hören ist, nicht schon vorher."""
        if getattr(self.mund, "zeigt_mit", False):
            self.mund.sage(text, zeige=self.blase)
        else:
            self.blase(text)
            self.mund.sage(text)

    def blase(self, text: str, rot: bool = False) -> None:
        """Text in der Sprechblase. Den Zustand der Figur setzt niemand von Hand: er folgt aus self.figur (figur.py)."""
        self._blase_zuletzt = text or ""
        if text:
            self.buehne.sende({"art": "sage", "text": text} | ({"rot": True} if rot else {}))
        self.figur.pruefe()

    def _stumm_zeigen(self, text: str) -> None:
        """Vom Mund im Videomodus (stumm): Was er sagen würde, zeigt die Sprechblase, auch Sätze, die sonst nur zu hören sind
        ("Die Sprechtaste klemmt", die Karte). Stand derselbe Satz (oder sein Anfang) schon in der Blase, bleibt sie, wie sie ist."""
        zuletzt = getattr(self, "_blase_zuletzt", "").strip().rstrip(".")
        if zuletzt and text.strip().startswith(zuletzt):
            return
        self.buehne.sende({"art": "sage", "text": text})

    def _fehler_zeigen(self, wort: str) -> None:
        """Für die Werkzeuge: der Pförtner hat gesperrt. Rot für 0.8 s, danach wieder der wirkliche Zustand."""
        self.figur.fehler()
        self.blase(wort, rot=True)

    def schirm_melden(self) -> None:
        self.augen.folge_dem_zeiger()
        self.werkzeuge.buehne_zum_auftrag()  # dorthin, oder sie bleibt bei der Tafel, von der er redet (schirme.py)

    # -- Aufträge ------------------------------------------------------------------------------------------------------
    def auftrag(self, text: str, befehl=None, markierung=None, kurz: str | None = None, darf_ablauf: str | bool = False, ablauf: bool = False, plan=None, erlaubnis=None) -> None:
        """kurz: was davon im Gespräch bleibt (Anweisungen zu Abläufen sind lang). darf_ablauf: Dieser Auftrag bringt ihm den Ablauf dieses Namens bei.
        ablauf: ein gelernter Ablauf mit Angaben, nach denen er fragen darf. plan: Er wird erst durchgesprochen. erlaubnis: das Ja zu diesem Plan (erlaubnis.py)."""
        if self.alltag.ueberholt() or self.zurueckgenommen() or getattr(self, "_beendet", False):  # Vorgemerktes, und eben kam ein Notstopp: Der gälte sonst nicht
            return
        if bleibt := befehl is not None and befehl.art == "dauer" and bool(befehl.teile[0]) and self.weg != "lokal":  # "Langer Auftrag: ...": derselbe Weg wie "... und bleib dran"
            text, befehl = befehl.teile[0], None
        self.plan = plan  # jeder andere Auftrag beendet das Durchsprechen: Ein späteres "Mach" meint dann nicht mehr diesen Plan
        nur_reden = bool(darf_ablauf or plan is not None)
        satzende, self._satzende_jetzt = getattr(self, "_satzende_jetzt", None), None
        # Für countdown_nur_mit_taste: wie dieser Auftrag kam. Gemerkt beim Start, nicht beim letzten Satz: Ein Satz, der
        # während des Auftrags kommt ("Ich bin noch dran"), ändert daran nichts. Unbekannt heisst: nicht mit Taste.
        # Ein Lernauftrag enthält Texte aus fremden Fenstern: nie mit den Rechten der Taste.
        self._auftrag_mit_taste, self._mit_taste_jetzt = getattr(self, "_mit_taste_jetzt", False) is True and not nur_reden, False
        self._bleibt_dran = False
        self._stoppuhr_los(satzende)
        self._sprache_zuletzt = sprache = textmodul.dieser_satz() or sprachwahl.fuer_satz(kurz or text, textmodul.grundsprache())
        self._antwort_klar = False

        def in_dieser_sprache():  # Antwort, Stimme, Tafel, Karte und Rückfrage: alles fragt texte.sprache()
            textmodul.fuer_auftrag(sprache)
            try:
                los()
            finally:
                textmodul.fuer_auftrag(None)
        self._wahl = wahl = self._denkwahl_fuer(self.nochmal.sinn(kurz or text))

        def los():
            try:
                self.werkzeuge.darf_ablauf, self._ablauf_laeuft = darf_ablauf, ablauf  # zuerst: Ein fester Befehl darf nie die Erlaubnis des letzten Auftrags erben
                self.werkzeuge.plan, self.werkzeuge.erlaubnis = plan, erlaubnis
                if getattr(self, "zettel", None) is not None:  # "Arbeite den Zettel ab", "Erklär mir Punkt 2"
                    self.zettel.beginne("" if nur_reden or self.chat.vom_chat else kurz or text)
                if befehl is not None:
                    try:
                        if self.fest(befehl):
                            self._stoppuhr_zeigen("bereit")  # feste Befehle haben kein bis_aktion_s: nicht messen
                            return
                    except Exception as e:  # fester Befehl kaputt: dann soll es Claude versuchen
                        self.protokoll.schreibe("fehler_fest", grund=repr(e)[:300])
                        if befehl.art in ("dauer", "bleib"):  # nie als gewöhnlicher Auftrag weiter: Der hätte den Countdown, und der Nutzer ist nicht da
                            self._ende_zeigen("fehler", T("programmfehler", name=type(e).__name__))
                            return
                if self.stopp.is_set():
                    return
                if self.chat.vom_chat:  # die Worte eines Chats sind nie seine, und seine gehen einen Chat nichts an
                    self.werkzeuge.gesagt.clear()
                else:
                    self.werkzeuge.gesagt.append(kurz or text)  # seine Worte, nicht die Anweisung eines Ablaufs
                self.hand.loslassen()
                self._eigenes_fenster_weg()
                if markierung is None:  # neuer Auftrag: seine flüchtigen Zeichnungen weg; zeigt der Nutzer darauf, bleiben sie
                    self.werkzeuge.wische_fluechtige("" if erlaubnis is not None else kurz or text, antwort=self.alltag.beantwortet(kurz or text))  # was stehen bleiben soll, bleibt bis "wisch weg"
                self.schirm_melden()
                self._kontingent = False  # neuer Versuch: Ist es noch leer, sagt es das Ende
                self._danach = []
                self._auftrag_seit, self._dauert_gesagt = time.monotonic(), False
                self.werkzeuge.gerade.beginne(kurz or text)
                self.werkzeuge.gerade.denkt()
                if wahl.grund == "im Satz" and wahl.sorgfalt and not self.chat.vom_chat:  # er will es gründlich und schön: zuerst sagen, dass es dauert
                    self.dauert_es(T("sorgfalt.los"))
                self.werkzeuge.satzende = satzende  # bis_aktion_s und bis_antwort_s im Eintrag tempo
                if konfigmodul.video_untertitel(self.k):  # was der Nutzer sagte, als Untertitel im Video
                    self.buehne.sende({"art": "prompt", "text": text})
                from .weiche import will_dranbleiben
                self._soll_dranbleiben = bleibt or bool((self._auftrag_mit_taste or getattr(self, "_mit_weckwort", False)) and not nur_reden and will_dranbleiben(kurz or text))
                if nur_reden or kurz or erlaubnis is not None or self.chat.vom_chat:  # Abläufe und Chats gehen nie über das Vorausdenken
                    self.voraus_weg("Ablauf oder Chat")
                if nur_reden and getattr(self, "strom", None) is not None:
                    self.strom.beginne(False)
                eigener, nochmal, gemeint = not (nur_reden or erlaubnis is not None or ablauf or self.chat.vom_chat), self.nochmal, self.nochmal.sinn(kurz or text)
                self.ohnemodi.vor_auftrag(gemeint, eigener)
                nochmal.beginne(text, seiner=eigener and not kurz and markierung is None)
                e = self.hirn.auftrag(text, markierung=markierung) if nur_reden else nochmal.spiele(self) or self._an_hirn(text, markierung)
                nochmal.ende(e)
                if getattr(self, "_leise", False) and getattr(self.hirn, "verlauf", None):  # damit "mach weiter" weiss, wo er war
                    self.hirn.verlauf[-1] = (*self.hirn.verlauf[-1][:2], self.werkzeuge.unterbrochen_text())
                threading.current_thread().ergebnis = e  # für einen Chat, der diesen Auftrag gegeben hat (chat.py)
                if kurz and getattr(self.hirn, "verlauf", None):
                    self.hirn.verlauf[-1] = (*self.hirn.verlauf[-1][:1], kurz, *self.hirn.verlauf[-1][2:])
                self._stoppuhr_ergebnis(text, e)
                self.buehne.sende({"art": "wischen", "nur": "nutzer"})
                gesagt = self._stopp_satz(e.text) if e.art == "gestoppt" else e.text
                self.protokoll.schreibe("auftrag", art=e.art, runden=e.runden, usd=e.usd, sekunden=e.sekunden,
                                        **({"grund": gesagt} if e.art != "fertig" else {}))
                verbrauch = T("kon.tokens", k=f"{e.ein / 1000:.1f}", aus=e.aus) if e.ein or e.aus else ""
                konto = (f" {konfigmodul.zweitkonto_name(texte_sprache())}"
                         if self.k["gehirn"].get("konto") == konfigmodul.ZWEITKONTO else "")
                geld = (T("kon.abo_gegenwert", konto=konto, usd=f"{e.gegenwert:.3f}") if e.gegenwert is not None else
                        T("kon.lokal_gratis") if self.weg == "lokal" else f"{e.usd:.3f} USD")
                zeile = e.text if e.art == "fertig" else uebersetze(e.text)  # was Claude sagt, bleibt Wort für Wort
                sag(T("kon.ergebnis", art=art_name(e.art), runden=e.runden, s=e.sekunden,
                      rest=", ".join(x for x in (verbrauch, geld) if x), text=zeile))
                if getattr(self, "debug", False) and e.zeiten:
                    from .bericht import tempo_satz
                    sag("  · " + tempo_satz({**e.zeiten, "weg": self.weg}))
                self._ende_zeigen(e.art, e.text, gesagt)
                self._soll_ich_dranbleiben()
                self.ohnemodi.zu_ende(e, gemeint, gesagt, eigener)
                if plan is not None:
                    if e.art != "fertig" or self.stopp.is_set():
                        if self.plan is plan:  # läuft ein alter Auftrag noch aus, gehört der wartende Plan schon dem neuen
                            self.plan = None
                    elif satz := plan.fertig(e.text, time.monotonic()):
                        self._sag_danach(satz)
                if e.art == "fertig" and (e.sekunden >= GESCHAFFT_AB_S or nur_ok(e.text)):  # ein langer Auftrag ist fertig: Die Figur zeichnet einen Haken
                    self.buehne.sende({"art": "geschafft"})
                if getattr(self, "_api_hinweis", False):  # Claudes Antwort hat die Blase überschrieben: der Hinweis bleibt dabei
                    self._api_hinweis = False
                    ende = uebersetze(e.text) if e.art != "fertig" else e.text
                    self.blase(f"{T('claude.api_kurz')}. {ende}")
            except Exception as fehler:  # nie still enden: der Faden starb früher wortlos, die Figur ging auf "ruht"
                self.protokoll.schreibe("programmfehler", grund=repr(fehler)[:300], wo="auftrag", stelle=stelle(fehler))
                satz = T("programmfehler", name=type(fehler).__name__)
                sag(T("kon.fehler_zeile", satz=satz))
                self.protokoll.schreibe("auftrag", art="fehler", grund=satz)
                try:
                    self._ende_zeigen("fehler", satz)
                except Exception:
                    pass
                if self.plan is plan:
                    self.plan = None
            finally:
                s = getattr(self, "_stoppuhr", None)
                if s is not None and s.get("laeuft"):
                    self._stoppuhr_zeigen("bereit")
                if self.werkzeuge.plan is plan:
                    self.werkzeuge.plan = None
                if self.stopp.is_set() and self.plan is plan:  # auch, wenn er stoppte, bevor es recht begann: Sonst gälte sein nächster Auftrag als Frage zu diesem Plan
                    self.plan = None
                if erlaubnis is not None:  # auch nach Stopp und Fehler: Was schon weg ist, sagt er
                    self._erlaubnis_ende(erlaubnis)
                self._nach_auftrag()
        self._stopps_davor = getattr(self, "_stopps", 0)
        self.stopp.clear()  # vor dem Start: ein Stopp danach gilt sicher für diesen Auftrag
        if self.zurueckgenommen() or self.alltag.ueberholt():
            self.stopp.set()  # er kam in genau diesem Augenblick
        self.arbeit = threading.Thread(target=in_dieser_sprache, daemon=True)
        self.arbeit.start()

    def _soll_ich_dranbleiben(self) -> None:
        """Kam ein langer Auftrag ohne Sprechtaste, fragt er erst hier, am Ende der gewöhnlichen Zeit. "Ja" oder "Bleib dran" genügt."""
        if (frage := self.lang.frage) and not self.stopp.is_set():
            self.lang.frage = ""
            self.alltag._biete("Bleib dran", frage)

    # -- Ein Satz, eine Sprache (sprachwahl.py) ------------------------------------------------------------------------------
    _sprache_zuletzt: str | None = None  # die des letzten Auftrags oder Angebots: Sie gilt auch für ein kurzes "Ja" darauf
    _antwort_klar = False  # ein deutlicher Satz von Claude hat gezeigt, in welcher Sprache er diesmal antwortet

    def satzsprache(self, text: str) -> str:
        """In welcher Sprache dieser Satz gilt. Kurzes ("Okay", "Die zweite") bleibt bei der, in der gerade geredet wird: im laufenden Auftrag und als
        Antwort auf seine Frage; sonst die Einstellung."""
        if (hier := textmodul.dieser_satz()) is not None:  # ein Satz im Satz (alltag._nochmals)
            return hier
        bisher = textmodul.grundsprache()
        if self.beschaeftigt():
            bisher = textmodul.sprache()
        elif self._sprache_zuletzt and self.alltag.erwartet_antwort():
            bisher = self._sprache_zuletzt
        return sprachwahl.fuer_satz(text, bisher)

    def claude_spricht(self, satz: str) -> None:
        """Gleich ist dieser Satz von Claude zu hören. Antwortet er doch in der anderen Sprache (er sollte etwas übersetzen), entscheidet sein erster
        deutlicher Satz, einmal je Auftrag: Sonst läse die deutsche Stimme Englisch vor, oder sie wechselte mitten in der Antwort."""
        if self._antwort_klar or (sp := sprachwahl.klar(satz)) is None:
            return
        self._antwort_klar = True
        if sp != textmodul.sprache():
            self.protokoll.schreibe("antwortsprache", soll=textmodul.sprache(), ist=sp)
            textmodul.auftrag_wechselt(sp)

    def _claude_sagt(self, satz: str) -> None:
        self.claude_spricht(satz)
        self.mund.sage(satz, zeige=self.blase)

    def _sag_danach(self, satz: str) -> None:
        """Ein Satz des Programms nach Claudes Schlussantwort; die bleibt in der Blase stehen."""
        sag(T("kon.fest", satz=satz))
        if getattr(self.mund, "zeigt_mit", False):
            self.mund.sage(satz, zeige=self.blase)
        else:
            self.blase(f"{getattr(self, '_blase_zuletzt', '')} {satz}".strip())
            self.mund.sage(satz)

    def _erlaubnis_ende(self, erlaubnis) -> None:
        """Das Ja galt für diesen einen Lauf. Er sagt, was er damit gesendet und gelöscht hat."""
        erlaubnis.ende()
        if self.werkzeuge.erlaubnis is erlaubnis:
            self.werkzeuge.erlaubnis = None
        satz = erlaubnis.bilanz()
        self.protokoll.schreibe("erlaubnis_ende", bilanz=satz)
        if satz:
            try:
                self._sag_danach(satz)
            except Exception as e:  # die Aufräumarbeiten danach müssen laufen
                self.protokoll.schreibe("programmfehler", grund=repr(e)[:300], wo="bilanz")

    @staticmethod
    def _stopp_satz(grund: str) -> str:
        """Was er sagt, wenn ein Auftrag angehalten wurde: immer mit dem wirklichen Grund."""
        if "Notstopp" in grund or grund.startswith("Unterbrochen"):  # mitten in einer Erklärung: Er hielt die Taste schon, als er "Stopp" sagte (werkzeuge._warte_auf_satz)
            return T("angehalten")
        if "Maus" in grund:
            return T("stopp.maus")
        return T("stopp.grund", grund=uebersetze(grund.strip().rstrip(".")))

    def _nach_auftrag(self) -> None:
        """Nach jedem Auftrag, wie er auch endete: keine Karte bleibt offen, das Ohr hört wieder zu wie vorher, die Figur
        zeigt den wirklichen Zustand, und auf dem Abo wartet schon der nächste Claude Code. Jeder Schritt für sich."""
        for schritt in (self._karte_schliessen, self.chat.auftrag_zu_ende, self._tempo_ende, self.ohnemodi.nach_auftrag, self.werkzeuge.arbeit_weg, self._ohr_zurueck, self.vorwaermen, self.figur.pruefe):
            try:
                schritt()
            except Exception as e:
                self.protokoll.schreibe("fehler_nach_auftrag", schritt=getattr(schritt, "__name__", "?"), grund=repr(e)[:200])

    def _karte_schliessen(self) -> None:
        """Hängt nach dem Auftrag noch eine Karte (Abo: Claude Code war schon weg), wartet niemand mehr auf sie. Sonst landete
        alles, was der Nutzer sagt, bis zu 2 Minuten bei ihr."""
        if getattr(self.freigabe, "offen", False):
            self.protokoll.schreibe("karte_nach_auftrag")
            self.stopp.set()  # die Karte sieht das sofort und geht zu; der nächste Auftrag setzt den Stopp zurück

    def _ohr_soll(self) -> bool:
        """Soll das Ohr ohne Taste zuhören? Auf Morph (immer_zuhoeren) oder im Modus immer, ausser er schläft ("schlaf")
        oder ein Vollbildspiel läuft."""
        return bool((self.k["ohr"]["immer_zuhoeren"] or self.immer()) and not self.figur.schlaeft and not getattr(self, "_spiel", False))

    def _ohr_zurueck(self) -> None:
        if self.ohr is not None and self._ohr_soll() and not self.ohr.zuhoeren.is_set():
            self.ohr.zuhoeren.set()
            self.protokoll.schreibe("ohr_zurueck", grund="war nach dem Auftrag aus")

    def _noch_dran(self, direkt: bool = True) -> None:
        """Der Nutzer spricht, während ein Auftrag läuft: nie still verwerfen. Gesagt nur, wenn der Satz sicher ihm galt (Taste oder
        "Morph"; im Modus "immer" sonst vielleicht ein Video), höchstens alle 15 s und ohne das Wort Stopp (sonst hörte er
        sich selbst); sonst nur die Blase."""
        self.protokoll.schreibe("ignoriert", grund="Auftrag läuft noch")
        self.buehne.sende({"art": "sage", "text": T("blase.noch_dran")})
        if direkt and time.monotonic() - getattr(self, "_noch_dran_zuletzt", -1e9) > 15:
            self._noch_dran_zuletzt = time.monotonic()
            self.mund.sage(T("noch_dran"))

    def _verworfen(self, dauer_s: float) -> None:
        """Vom Ohr: eine Aufnahme mit Sprechtaste war zu lang (ab 45 s) und gilt nicht. Das sagt er, statt still nichts zu tun.
        Klemmt die Taste (46 s), sagt es die Tastenschleife."""
        self.protokoll.schreibe("ignoriert", grund="Sprechtaste zu lange gehalten", sekunden=round(dauer_s, 1))
        if getattr(self.sprechtaste, "klemmt", False):
            return
        satz = T("taste.zu_lang")
        sag(f"  ! {satz}")  # schon in der eingestellten Sprache
        self.blase(T("blase.zu_lang"), rot=True)
        self.mund.sage(satz)

    _stopps_davor = 0  # so viele Notstopps gab es, als dieser Auftrag begann

    def _ende_zeigen(self, art: str, text: str, gestoppt: str | None = None) -> None:
        """Ende eines Auftrags oder Schwarms: Blase und Stimme; die Figur folgt (Fehler kurz rot, Stopp kurz grau, Kontingent leer: Mond).
        Sätze des Programms (nicht von Claude) sind deutsch geschrieben: auf Englisch über die Vorlagen in texte.py."""
        self._kontingent = art == "fehler" and "Kontingent ist gerade aufgebraucht" in text
        if art != "fertig" or text in ("Erledigt.", "Kein Ergebnis."):  # was Claude sagt, bleibt Wort für Wort
            text = uebersetze(text)
        leise, self._leise = getattr(self, "_leise", False), False
        if art != "gestoppt" and getattr(self, "_stopps", 0) != self._stopps_davor:  # sein Stopp kam in dem Augenblick, in dem die Antwort oder ein Fehler kam: Er will Ruhe
            art, gestoppt = "gestoppt", None
        if art == "gestoppt" and leise:  # er redet gerade selbst: kein "Angehalten" dazwischen, und sein Satz kommt gleich dran
            self.blase("")  # der halbe Satz bleibt nicht stehen
            self.alltag.ende("fertig", "")
        elif art == "gestoppt":
            self.figur.halt()
            self.alltag.ende(art, text)
            grund = uebersetze(gestoppt) if gestoppt else T("angehalten")
            if grund == T("angehalten"):  # er selbst sagte Stopp, meist um es gleich neu zu sagen: nur zeigen, nicht dazwischenreden
                self.blase(T("blase.gestoppt"))
            else:
                self.blase(T("blase.gestoppt"), rot=True)
                self.mund.sage(grund)
        elif art == "fertig" and nur_ok(text):  # er sieht oder hört es ohnehin (hirn.SYSTEM): still, nur das Häkchen
            self.alltag.ende(art, "")
            self.blase("")
            if self._danach:
                self._danach_umstellen()
        elif art == "fertig":
            self.claude_spricht(text)
            strom = getattr(self, "strom", None)
            rest = strom.rest(text) if strom is not None and (strom.schon or strom.verstummt) else text
            hinein = strom is not None and strom.verstummt and (not rest or bool(self.werkzeuge.hoert_zu()))  # der Nutzer redete hinein: nur zeigen, still
            self.alltag.ende(art, "" if hinein else text)  # eine Rückfrage? Dann genügt danach die Antwort, ohne Weckwort
            if hinein:
                self.blase(text)
                if not self.mund.spricht.is_set():
                    self.alltag.stimme_fertig()
            elif rest:
                self._sprich(rest)
            elif not self.mund.spricht.is_set():  # alles schon gesagt, während Claude schrieb
                self.alltag.stimme_fertig()
            if self._danach:
                self._danach_umstellen()
        else:
            self.figur.fehler()
            self.blase(text, rot=True)  # ganz: Bei ausgeschalteter Stimme ist sie alles, was er erfährt
            self.mund.sage(text)

    def _kontingent_merken(self, stand) -> None:
        """Was Claude Code nach einem Auftrag über das Abo meldet (rate_limit_event). Nur merken; gefragt wird mit "Wie viel Kontingent"."""
        if isinstance(stand, dict):
            self.abo_stand = stand

    def beschaeftigt(self) -> bool:
        return bool(self.arbeit and self.arbeit.is_alive())

    def redet_nur(self) -> bool:
        """Erklärt er gerade etwas oder spricht seine Antwort, ohne am PC etwas zu tun? Dann darf man ihn mitten im Satz unterbrechen."""
        strom = getattr(self, "strom", None)
        return self.beschaeftigt() and bool(getattr(getattr(self, "werkzeuge", None), "erklaert", False) or strom is not None and strom.redet_nur)

    def verstummen(self) -> None:
        """Der Nutzer redet hinein (Sprechtaste oder Weckwort): sofort still, und vom Rest dieser Antwort nichts mehr. Eine Erklärung hält
        an und wartet auf seinen Satz (werkzeuge._warte_auf_satz)."""
        if not self.unterbrach():
            self._unterbrach, self._unterbrach_zuletzt = self.arbeit if self.redet_nur() else None, time.monotonic()
        if getattr(self, "strom", None) is not None and self.beschaeftigt():
            self.strom.halt()  # zuerst: Sonst reiht Claude gerade noch einen Satz ein
        self.mund.still()
        if getattr(getattr(self, "werkzeuge", None), "erklaert", False):
            self.werkzeuge.dazwischen.set()

    _spricht_nr, _gerufen_bis = None, 0.0

    def redet_er(self) -> bool:
        """Redet der Nutzer gerade mit ihm? Dann fällt er ihm nicht ins Wort; was er tut, läuft weiter. Mit Taste, nach dem Weckwort (auch mitten im Satz
        erkannt), nach "Morph" allein und bei der Antwort auf eine Frage."""
        o, jetzt = self.ohr, time.monotonic()
        if o is None or getattr(self.sprechtaste, "klemmt", False):
            return False
        if self.sprechtaste() or o.erkennt_taste.is_set() or jetzt < self._gerufen_bis:
            return True
        if (nr := self._spricht_nr) is not None:
            if o.nimmt_auf(nr):
                return True
            self._spricht_nr = None
        wach = jetzt < getattr(self, "_wach_bis", 0) or self.immer() and jetzt - o.begonnen.get(o._nr, -1e9) < 6  # im Modus "immer" kann es auch der Fernseher sein: nur kurz
        return bool(wach and o.redet())

    def gerufen(self, text: str, nr, hall: bool) -> bool:
        """Vom Ohr (Erkenner-Faden), mitten im Satz: Fiel sein Name? Dann ist er sofort still, nicht erst, wenn der Satz zu Ende ist. hall: Er war dabei
        selbst zu hören; dann zählt der Name auch weiter hinten, ausser er sagte ihn eben selbst."""
        from .weiche import ab_weckwort, ohne_weckwort
        weck = self.k["ohr"]["weckwoerter"]
        if (ab_weckwort if hall else ohne_weckwort)(text, weck) is None:
            return False
        if hall and any(time.monotonic() - wann < 12 and ab_weckwort(satz, weck) is not None for wann, satz in tuple(getattr(self.mund, "gesagt", ()))):
            return False
        if getattr(self.freigabe, "offen", False):  # was für eine Karte gilt, entscheidet nur der ganze Satz
            return False
        if self._spricht_nr != nr:
            self._spricht_nr = nr
            if self.mund.spricht.is_set() or getattr(self.werkzeuge, "erklaert", False):
                self.protokoll.schreibe("hingehoert", hall=hall)
                self.verstummen()
        return True

    _unterbrach, _unterbrach_zuletzt = None, 0.0

    def unterbrach(self) -> bool:
        """Redet der Nutzer gerade hinein, und dieser Auftrag redete da nur? Bis sein Satz erkannt ist, vergehen Sekunden; so lange fängt Claude nichts an."""
        if self._unterbrach is None or self._unterbrach is not self.arbeit or not self.beschaeftigt():
            return False
        if self.werkzeuge.hoert_zu():
            self._unterbrach_zuletzt = time.monotonic()
        return time.monotonic() - self._unterbrach_zuletzt < HINEIN_S

    def leise_halt(self) -> None:
        """Was er gerade erklärt, endet, ohne "Angehalten" und ohne die Tafel zu wischen. Der neue Satz ist dran."""
        self._leise = True
        self.stopp.set()
        if getattr(self, "strom", None) is not None:
            self.strom.halt()
        self.mund.still()
        self.protokoll.schreibe("unterbrochen", erklaerung=bool(getattr(self.werkzeuge, "erklaert", False)))

    def fest(self, b) -> bool:
        """Feste Befehle ohne Modell. Gibt False, wenn es doch Claude braucht. Nie still (Probelauf 21.12. 15:20: "Chrome left,
        notepad right" ordnete ohne ein Wort): Hat ein Befehl keine Zeile [fest] geschrieben, schreibt sie diese Hülle."""
        self._fest_zeile = False
        ok = self._fest(b)
        if ok and getattr(getattr(self, "werkzeuge", None), "taten", None) is not None:
            self.werkzeuge.taten.selbst(b.art, b.text)
        if ok and not getattr(self, "_fest_zeile", False) and b.art != "mehrere":
            teile = ", ".join(t for t in b.teile if isinstance(t, str))
            sag(T("kon.fest", satz=f"{b.art}{': ' + teile if teile else ''}"))
        return ok

    def _fest(self, b) -> bool:
        if b.art == "mehrere":  # "Privatkonto und Opus": nacheinander, jede mit ihrem eigenen Satz
            for teil in b.teile:
                self.fest(teil)
            return True
        if b.art in ("grund", "hier", "knapp", "eigene", "unterlagen"):  # ohnemodi.ARTEN. False: Claude antwortet, bei Unterlagen liegt der Ordner bereit
            return self.ohnemodi.fest(b)
        if b.art == "kontingent" and self.weg == "abo":  # auf den anderen Wegen: was es kostet
            from .abo import kontingent_satz
            self.antwort(kontingent_satz(getattr(self, "abo_stand", None)))
            return True
        if b.art in ("kosten", "kontingent"):
            letzt, tag = self.kostenbuch.auftrag, self.kostenbuch.tag()
            satz = (T("kosten.satz", cent=f"{letzt * 100:.0f}", tag=f"{tag:.2f}") + " "
                    + {"abo": T("kosten.abo"), "lokal": T("kosten.lokal")}.get(self.weg, "")).strip()
            self.antwort(satz)
            return True
        if b.art in ("modell", "schnell"):
            if b.art == "modell":
                satz = self.einstellen("modell", b.teile[0])
                self.antwort(satz)
                return True
            else:
                wert = b.teile[0] == "an"
                self.k["gehirn"]["schnell"] = wert
                satz = T("schnell.aus") if not wert else T("schnell.an") if self.weg == "api" and self.k["gehirn"]["modell"] == "claude-opus-5-5" else T("schnell.wirkt_nicht")
            konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "gehirn", "modell" if b.art == "modell" else "schnell", wert)
            self.protokoll.schreibe("einstellung", art=b.art, wert=str(wert))
            self.antwort(satz)
            return True
        if b.art == "stimme":  # was Claude auf Wunsch umstellt (_danach_umstellen); der Satz des Nutzers geht schon in alltag dorthin
            return self.alltag._eigen(b)
        if b.art == "persistent":
            self.antwort(self.persistent_modus(b.teile[0] == "an", mit_taste=getattr(self, "_mit_taste_jetzt", False) is True))
            return True
        if b.art == "speicher":
            self.antwort(self.speicher_satz())
            return True
        if b.art == "vergleich":
            self.antwort(self.vergleiche())
            return True
        if b.art == "denken":
            self.antwort(self.denke(b.teile[0], b.teile[1:] == ("immer",)) + (T("denken.nicht_lokal") if self.weg == "lokal" else ""))
            return True
        if b.art in ("weg", "konto"):
            satz = self.einstellen(b.art, b.teile[0])
            self.antwort(satz)
            return True
        if b.art == "schliessen":
            from .pfoertner import TERMINALS
            f = self.haende.finde_fenster(b.teile[0])
            if f is None or f.prozess.lower() in TERMINALS:
                return False  # dann soll es Claude suchen; Terminals schliesst er nie ohne Karte
            self.w.schliesse(f.hwnd)
            self._zeig_nur(T("fest.geschlossen", name=_gross(b.teile[0])))
            return True
        if b.art == "oeffnen":
            if self.werkzeuge.fester_schirm(getattr(self.haende, "monitore", lambda: [])()) is not None:
                # Arbeitsbildschirm gewählt: wie das Werkzeug oeffne warten, bis das Fenster da ist, und es dorthin legen
                self.werkzeuge.oeffne(b.teile[0], selbst=True)
                self._zeig_nur(T("apps.oeffnet", name=_gross(b.teile[0])))
                return True
            ok, text = self.apps.oeffne(b.teile[0])
            if not ok:
                self.blase(uebersetze(text))
                sag(T("kon.fest_claude", text=uebersetze(text)))
                return False
            self._zeig_nur(uebersetze(text))
            return True
        if b.art == "sofort":
            return sofort.tu(self, b)
        if b.art == "anordnen":
            return self._anordnen(b)
        if b.art == "ordnen":
            return self._ordnen(b)
        if b.art == "vorlesen":
            from .pfoertner import ERLAUBT, pruefe
            if pruefe("markierung", {}, self.haende.lage_vorn(), self.k.regeln).art != ERLAUBT:
                self.mund.sage(T("fenster_gesperrt"))
                return True
            text = self.haende.markierung()
            if not text and _LIES_WAS.search(b.text) and self.weg != "lokal":  # "Lies mir die Mail vor", und nichts ist markiert: Claude sieht, welche
                return False
            text = text or T("keine_markierung")
            with sprachwahl.wie_im_text(text):
                self.mund.sage(text)
            return True
        if b.art == "zettel" and b.teile[0] == "griff":
            return zettelmodul.fuehre(self, b.teile[1])
        if b.art == "zettel" and b.teile[0] in ("weg", "zurueck"):
            return self._zettel_ohne_claude(*b.teile)
        if b.art == "tafel" and b.teile[0] in ("schirm", "es"):  # auf den anderen Bildschirm
            self.blase(T(self.werkzeuge.tafel_auf_schirm(b.teile[1])))
            return True
        if b.art == "schieben":  # "Schieb Brave auf den linken Bildschirm"
            return self.werkzeuge.fenster_auf_schirm(*b.teile)
        if b.art == "tafel":
            was, wert = b.teile
            stand = self.werkzeuge.tafel_umziehen(wert) if was == "ort" else self.werkzeuge.tafel_umziehen(mal=wert)
            if not self.beschaeftigt():  # während er erklärt, kein Wort dazwischen
                ort = T("tafel." + wert.replace(" ", "_")) if was == "ort" and wert else ""
                self.blase(T("tafel.steht", ort=ort) if stand and ort else T("tafel.naechste", ort=ort) if ort else T("tafel.frei") if was == "ort" else T("tafel.mass" if stand else "tafel.mass_naechste"))
            return True
        if b.art == "zeigdich":
            return self.zeig_dich()
        if b.art == "pruefdich":
            from .selbsttest import pruef_dich
            return pruef_dich(self, *b.teile, sag=sag)
        if b.art == "raum":
            self.werkzeuge.modell_aendern(*b.teile)
            return True
        if b.art == "farbe":
            return self.werkzeuge.faerbe(*b.teile)
        if b.art == "kopie":
            return self._kopiere(*b.teile)
        if b.art == "zettel":
            an, zettel = b.teile[0] == "an", self.zettel
            gibt = zettel.zeige(an)
            self.antwort(T("zettel.keiner" if not gibt else "zettel.an" if an else "zettel.aus"))
            return True
        if b.art == "bleib":
            return self._bleib_dran(b.text)
        if b.art == "dauer":
            self._dauer(b.text, b.teile[0], b.teile[1] == "weiter")
            return True
        if b.art == "wischen":
            self._gewischt = time.monotonic()
            zettel = getattr(self, "zettel", None)
            if not self.werkzeuge.zeichnungen and zettel is not None and zettel.zettel and zettel.sichtbar:  # nur noch der Zettel steht: dann ist er gemeint
                zettel.zeige(False)
                self.antwort(T("zettel.aus"))
                return True
            self.werkzeuge.wische_alles()  # auch was stehen bleiben sollte, und er vergisst es
            self.blase(T("blase.gewischt"))
            return True
        if b.art == "schwarm":
            if not b.teile[0]:
                self.antwort(T("schwarm.was"))
                return True
            fehlt = self._schwarm_ohne_schluessel()
            if fehlt:
                self.antwort(fehlt)
                return True
            self.kostenbuch.neuer_auftrag()  # ein eigener Auftrag, nicht über das Hirn
            self.blase(T("blase.schwarm"))
            e = self.leiter().los(b.teile[0], int(self.k.werte.get("schwarm", {}).get("max_helfer", 4)))
            sag(T("kon.schwarm_ergebnis", art=art_name(e.art), n=len(e.teile), s=e.sekunden, usd=f"{e.usd:.3f}") + " "
                + uebersetze(e.text))
            self._ende_zeigen(e.art, uebersetze(e.text))  # nach Claudes Zusammenfassung folgen deutsche Sätze des Schwarms
            return True
        if b.art == "schwarm_weg":
            self.antwort(self.schwarm_weg(b.teile[0]))
            return True
        if b.art == "schwarm_modell":
            self.antwort(self.schwarm_modell(b.teile[0]))
            return True
        if b.art == "zahlwoerter":
            self.antwort(self.zahlwoerter(b.teile[0] == "an"))
            return True
        if b.art == "schwarm_zu":
            self.antwort(uebersetze(self._leiter.schliessen()) if self._leiter else T("schwarm.keine_fenster"))
            return True
        if b.art == "ohr":
            self.antwort(self.zuhoermodus(b.teile[0]))
            return True
        if b.art == "aussehen":
            self.antwort(self.aussehen(b.teile[0]))
            return True
        if b.art == "stoppuhr":
            self.antwort(self.stoppuhr(b.teile[0] == "an"))
            return True
        if b.art == "videomodus":
            self.antwort(self.videomodus(b.teile[0] == "an", ansage=True))
            if getattr(self, "_stumm_danach", False):  # erst nach dem letzten hörbaren Satz stumm (Mund prüft beim Einreihen)
                self._stumm_danach = False
                self.mund.stumm = True
            return True
        if b.art == "mikrofon":
            self.antwort(self.mikrofon_befehl(*b.teile))
            return True
        if b.art == "arbeitsschirm":
            self.antwort(self.arbeitsschirm(b.teile[0]))
            return True
        if b.art == "sprache":
            self.antwort(self.sprache(b.teile[0]))
            return True
        if b.art == "schlaf":
            self.ohr and self.ohr.zuhoeren.clear()
            self.figur.schlafen(True)
            self.blase(T("blase.schlafe"))
            return True
        if b.art == "weiter":
            self.ohr and (self.k["ohr"]["immer_zuhoeren"] or self.immer()) and self.ohr.zuhoeren.set()
            self.figur.schlafen(False)
            self.blase(T("blase.wieder_da"))
            return True
        return False

    def kopiert_nebenbei(self, b) -> bool:
        """"Kopier die Tafel", während er nur erklärt: Dafür muss er nicht aufhören. Hat er gerade die Hände am PC, kommt es danach dran."""
        return b.art == "kopie" and b.teile[1] == "ablage" and self.beschaeftigt() and self.redet_nur()

    def _kopiere(self, was: str, wohin: str) -> bool:
        """"Kopier die Tafel", "Füg das Modell hier ein": ein Bild davon, ohne Claude. False, wenn nichts mehr dasteht."""
        from .werkzeuge import FalscheEingabe, Gestoppt
        w, ein, mitten = self.werkzeuge, wohin == "einfuegen", self.beschaeftigt() and threading.current_thread() is not self.arbeit
        if not w.zeichnung_da(was):
            return False
        try:
            if ein:
                self._eigenes_fenster_weg()
            schwarz = w.kopiere(was, ein)
        except Gestoppt:
            self._zeig_nur(T("blase.gestoppt"))
            return True
        except (FalscheEingabe, OSError) as e:  # nie an Claude weiter: Dem ginge es gleich
            self.protokoll.schreibe("fehler", name="kopie", grund=fuers_protokoll(e)[:300])
            (self._zeig_nur if mitten else self.antwort)(T("kopie.hier_nicht" if ein and isinstance(e, FalscheEingabe) else "kopie.geht_nicht"))
            return True
        self.protokoll.schreibe("kopie", was=was, wohin=wohin, schwarz=schwarz)
        satz = T("kopie.eingefuegt" if ein else "kopie.da") + (" " + T("kopie.schwarz") if schwarz else "")
        (self._zeig_nur if mitten or ein and not schwarz else self.antwort)(satz)  # Eingefügtes sieht er; mitten in einer Erklärung redet er sich nicht hinein
        return True

    def _zettel_ohne_claude(self, was: str, name: str) -> bool:
        """"Merkzettel löschen", "Einkaufszettel löschen", "Hol den Zettel zurück": ohne Modell, geht also auch ohne Kontingent. False, wenn
        es keinen passenden gibt."""
        from .zettel import ZettelFehler
        z = self.zettel
        try:
            if was == "zurueck":
                treffer = z.finde(name, weggelegt=True) if name else None
                if name and treffer is None:
                    return False
                z.zurueck(treffer)
                self.antwort(T("zettel.an"))
                return True
            treffer = z.finde(name) if name else None
            if not z.zettel or (name and treffer is None):
                return False
            weg = z.weg(treffer)
        except ZettelFehler:
            return False
        self.antwort(T("zettel.weg") if len(weg) == 1 else T("zettel.weg_alle", n=len(weg)))
        return True

    # -- Ordner-Modus und Abläufe ----------------------------------------------------------------------------------------------
    def _wissen(self, b, text: str) -> None:
        """Feste Befehle dazu. Suchen im Dateisystem dauert einen Moment, darum ein eigener Faden."""
        if b.art == "ordner":
            self._ordner_lauf += b.teile[0] != "stand"
            threading.Thread(target=textmodul.mitnehmen(self._ordner_befehl), args=(*b.teile, self._ordner_lauf), daemon=True).start()
            return
        if b.art == "gewohnheit":
            was, name = b.teile
            if was == "liste":
                alle = self.gewohnheiten.alle
                self.antwort(T("gewohnheit.liste", liste="; ".join(f"{i}. {g}" for i, g in enumerate(alle, 1))) if alle else T("gewohnheit.keine"))
            elif was == "weg":
                weg = self.gewohnheiten.weg(name)
                self.antwort(T("gewohnheit.weg", was=weg[:120]) if weg else T("gewohnheit.unklar"))
            else:
                self.antwort(T("gewohnheit.dazu") if self.gewohnheiten.dazu(name) else T("gewohnheit.voll"))
            return
        was, name, mehr = b.teile
        from . import ablaeufe as ab
        if was == "liste":
            alle = list(self.ablaeufe.alle.values())
            self.antwort(T("ablauf.liste", n=len(alle), namen=", ".join(a["titel"] for a in alle[:12])) if alle else T("ablauf.keine"))
        elif was == "weg":
            self.antwort(T("ablauf.weg", name=name) if self.ablaeufe.weg(name) else T("ablauf.unbekannt", name=name))
        elif was == "zurueck":
            titel = self.ablaeufe.zurueck(name)
            self.antwort(T("ablauf.zurueck", name=titel) if titel else T("ablauf.unbekannt", name=name))
        elif self.weg == "lokal":
            self.antwort(T("ablauf.lokal"))
        elif was == "erklaeren":
            self.auftrag(ab.erklaerauftrag(name, mehr), kurz=text, darf_ablauf=name)
        elif was == "merken":
            getan = self.werkzeuge.getan or self.werkzeuge.getan_zuletzt
            if not getan:
                self.antwort(T("ablauf.nichts_getan"))
                return
            self.auftrag(ab.merkauftrag(name, getan), kurz=text, darf_ablauf=name)
        elif was == "lernen":
            self._aufnahme_los(name)
        elif was == "welcher":
            self.ohnemodi.welcher(name.split("|"), text)
        else:
            a, zusatz = self.ablaeufe.zerlege(name)
            zusatz = mehr or zusatz  # am Sinn erkannt: Claude bekommt seinen ganzen Satz dazu
            if a is None:  # "Ablauf einer Vorlesung": kein gelernter, dann ein gewöhnlicher Auftrag
                self.auftrag(text)
                return
            n = len(a["schritte"])
            self._sprich(T("ablauf.erkannt" if n > 1 else "ablauf.erkannt_eins", name=a["titel"], n=n))
            if getattr(self, "_mit_taste_jetzt", False) is True and not self.chat.karten():  # nur mit Taste gibt es das eine Ja, also nur dann zuerst den Plan
                from .erlaubnis import Plan
                self._plan_los(Plan(a, zusatz), text)
                return
            self.ablaeufe.gelaufen(a["name"])
            self.auftrag(self.ablaeufe.anleitung(a, zusatz), kurz=text, ablauf=bool(a["angaben"]))

    def _plan_los(self, plan, text: str) -> None:
        """Den Ablauf durchsprechen, noch nichts tun."""
        from .ablaeufe import planauftrag
        self.auftrag(planauftrag(self.ablaeufe.anleitung(plan.ablauf, plan.zusatz), plan.davor, plan.worte), kurz=text, plan=plan)

    def _plan_hoert(self, b, text: str, mit_taste: bool, satzende: float | None) -> bool:
        """Ein Ablauf ist durchgesprochen und wartet: Ja mit gehaltener Taste (oder getippt) startet ihn, Nein verwirft ihn, ein anderer freier Satz ist eine
        Rückfrage oder Korrektur, und danach braucht es ein neues Ja. Feste Befehle gehen ihren gewohnten Weg."""
        from .erlaubnis import OFFEN_S, Erlaubnis
        from .weiche import ja_zum_plan, lieber_nicht, nein_zum_angebot, norm, soll_warten
        plan = self.plan
        if plan is None or self.beschaeftigt():
            return False
        if time.monotonic() - plan.seit > OFFEN_S or self.chat.karten():
            self.plan = None
            return False
        if soll_warten(text) or norm(text) in ("noch nicht", "not yet"):
            plan.seit = time.monotonic()
            self.blase(T("karte.ich_warte"))
            return True
        if b.art == "lassen" or nein_zum_angebot(text) == "" or lieber_nicht(text):
            self.plan = None
            self.werkzeuge.wische_fluechtige()
            self.antwort(T("plan.verworfen"))
            return True
        if b.art != "frei":
            return False
        if plan.regeln is None or not ja_zum_plan(text):
            from .erlaubnis import Plan
            self._plan_los(Plan(plan.ablauf, plan.zusatz, plan, text), text)
        elif not mit_taste:
            self.protokoll.schreibe("ignoriert", grund="Ja zum Ablauf ohne Taste")
            self.antwort(T("plan.taste"))
        elif self.alltag.spielt_nach or (satzende is not None and satzende < plan.seit):  # gesagt, bevor es den Plan gab
            self.antwort(T("plan.nochmals"))
        else:
            from .ablaeufe import jetzt_los
            a = plan.ablauf
            self.protokoll.schreibe("plan_ja", ablauf=a["name"], regeln=[str(r) for r in plan.regeln])
            self.ablaeufe.gelaufen(a["name"])
            self.auftrag(jetzt_los(self.ablaeufe.anleitung(a, plan.zusatz), plan.erzaehlt, plan.worte, [r.satz() for r in plan.regeln]), kurz=text,
                         ablauf=bool(a["angaben"]), erlaubnis=Erlaubnis(plan.regeln, self.stopp))
        return True

    def _aufnahme_los(self, name: str) -> None:
        from . import uia
        from .ablaeufe import Aufnahme, WindowsPC
        if not name:
            self.antwort(T("ablauf.wie_heisst"))
            return
        self.aufnahme = Aufnahme(name, WindowsPC(self.w, uia, self.sprechtaste), self.k.regeln, melde=lambda n: self._aufnahme_zeigen(n))
        self.protokoll.schreibe("ablauf_aufnahme", an=True)
        self._aufnahme_zeigen(0)
        self.antwort(T("ablauf.schau", name=name))
        self.aufnahme.start()

    def _aufnahme_zeigen(self, n: int) -> None:
        a = self.aufnahme
        self.buehne.sende({"art": "aufnahme", "an": a is not None, "text": T("ablauf.schild", name=a.name[:40], n=n) if a is not None else ""})
        if a is not None and a.laeuft and a.zu_lang:
            def zeit_um():
                with self._satz_sperre:  # wie nach einem Satz: Sonst begänne daneben vielleicht noch ein zweiter Auftrag
                    self._aufnahme_ende()
            threading.Thread(target=zeit_um, daemon=True).start()

    def _aufnahme_satz(self, text: str) -> bool:
        """Was der Nutzer sagt, während er etwas vormacht: Schluss, verwerfen, sonst eine Erklärung dazu."""
        from .weiche import AUFNAHME_FERTIG, AUFNAHME_WEG, norm
        if self.aufnahme is None:
            return False
        t = norm(text)
        if t in AUFNAHME_FERTIG:
            self._aufnahme_ende()
        elif t in AUFNAHME_WEG:
            self._aufnahme_ende(verwerfen=True)
        else:
            self.aufnahme.notiz(text)
            self.blase(T("ablauf.notiert"))
        return True

    def _aufnahme_nehmen(self):
        """Wer sie beendet (Satz, Notstopp, Zeitgrenze), bekommt sie, und nur einer: Sonst lernte er zweimal dasselbe."""
        with AUFNAHME_SPERRE:
            a, self.aufnahme = self.aufnahme, None
        return a

    def _aufnahme_ende(self, verwerfen: bool = False) -> None:
        stopps, a = getattr(self, "_stopps", 0), self._aufnahme_nehmen()
        if a is None:
            return
        schritte = a.ende(verwerfen)
        if stopps != getattr(self, "_stopps", 0):  # Stopp, während er noch auswertete
            self._aufnahme_zeigen(0)
            return
        self._aufnahme_zeigen(0)
        self.protokoll.schreibe("ablauf_aufnahme", an=False, schritte=len(schritte), verworfen=verwerfen)
        if verwerfen or not schritte:
            self.antwort(T("ablauf.verworfen" if verwerfen else "ablauf.leer"))
            return
        from .ablaeufe import lernauftrag
        self.blase(T("ablauf.verstehe"))
        self.auftrag(lernauftrag(a.name, schritte), kurz=T("ablauf.verlauf", name=a.name), darf_ablauf=a.name)

    _ordner_lauf = 0  # Nummer des letzten Befehls: Eine lange Suche gilt nicht mehr, wenn danach "aus" oder ein anderer Ordner kam

    def _ordner_befehl(self, was: str, name: str, lauf: int | None = None) -> None:
        from .ordner import WURZELN, finde
        stopps = getattr(self, "_stopps", 0)
        if was == "stand":
            self.antwort(T("ordner.stand", name=self.ordner.name) if self.ordner.an_ist else T("ordner.welcher"))
            return
        if was == "vergiss":
            pfad, weg = self.ohnemodi.unterlagen.kennt(name), self.ohnemodi.unterlagen.vergiss(name)
            if weg and self.ordner.name == weg:
                self.ordner.aus()
            if weg and pfad is not None and pfad.name == weg:
                self.ordner.vergiss(pfad)
            self.antwort(T("unterlagen.vergessen", name=weg) if weg else T("unterlagen.unbekannt", name=name))
            return
        if was == "aus":
            an, self.ohnemodi.unterlagen.von_selbst = self.ordner.an_ist, False
            self.ordner.aus()
            self.antwort(T("ordner.aus" if an else "ordner.war_aus"))
            return
        if self.weg == "lokal":
            self.antwort(T("ordner.lokal"))
            return
        if not name:  # "diesen Ordner": der im vordersten Explorer-Fenster
            vorn = next((f for f in self.haende.fenster() if f.prozess.lower() == "explorer.exe" and f.titel.strip()), None)
            pfad = getattr(self.w, "explorer_pfad", lambda hwnd: "")(vorn.hwnd) if vorn is not None else ""
            titel = pfad or (vorn.titel if vorn is not None else "")
            import re
            name = re.sub(r"\s+(?:und|and)\s+\d+\s+.*$|\s+[-–]\s+(?:Datei-)?(?:Explorer|File Explorer)$", "", titel).strip()
            if not name:
                self.antwort(T("ordner.welcher"))
                return
        eigene = (self.k.werte.get("ordner") or {}).get("wurzeln")
        wurzeln = [str(x) for x in eigene] if isinstance(eigene, list) and eigene else [*WURZELN, *(v for v in (__import__("os").environ.get("OneDrive"),) if v)]
        treffer = self.ohnemodi.bestaetigt(name, lambda: finde(name, wurzeln))  # ohne Taste ging nur, was er schon bestätigt hat: dann genau diesen, nie einen gleichnamigen
        if stopps != getattr(self, "_stopps", 0) or lauf not in (None, self._ordner_lauf):
            return
        if not treffer:
            self.antwort(T("ordner.nicht_gefunden", name=name))
            return
        if len(treffer) > 1:
            self.antwort(T("ordner.mehrere", namen=", ".join(f"{p.name} in {p.parent.name}" for p in treffer)))
            return
        self.protokoll.schreibe("ordner_modus", an=True)
        self.ohnemodi.unterlagen.merke(name, treffer[0])  # beim nächsten Mal genügt der Satz
        self.ohnemodi.unterlagen.von_selbst = False
        self.ordner.an(treffer[0])
        self.antwort(T("ordner.an", name=treffer[0].name))

    # -- Seine Anzeige stürzt ab oder ist nicht zu sehen (buehne.Buehne) ----------------------------------------------------------
    _gesucht = -1e9  # wann der Nutzer ihn zuletzt nicht sah

    def _buehne_neu(self, grund: str) -> None:
        """Die Bühne läuft wieder. Was sie nicht wissen kann, kommt von hier; die Zeichnungen nicht: Vielleicht starb sie an einer."""
        from . import uia
        uia.EIGENE_PIDS |= self.buehne.pid
        einfacher = getattr(self.buehne, "dreid", "")
        sag("  " + T("buehne.kon", grund=grund) + (" " + T(f"buehne.dreid.{einfacher}") if einfacher else ""))
        if (w := getattr(self, "werkzeuge", None)) is not None:
            w.wische_alles()
        if (vorhang := getattr(self, "vorhang", None)) is not None and vorhang.an:
            vorhang.schalten(True)
        self.blase(T("buehne.wieder_da"))

    def _buehne_aus(self, grund: str) -> None:
        sag("  " + T("buehne.kon", grund=grund) + " " + T("buehne.aus"))
        self.mund.sage(T("buehne.aus"))

    def zeig_dich(self) -> bool:
        """"Ich sehe dich nicht mehr": Er kommt auf den Bildschirm mit der Maus, in die Mitte. Rührt sich die Bühne nicht, oder sagt der Nutzer es gleich
        nochmals, startet sie neu."""
        from .buehne import krank
        b, jetzt = self.buehne, time.monotonic()
        nochmal, self._gesucht = jetzt - self._gesucht < 90, jetzt
        lebt = b.lebt() and not krank(b.frage({"art": "puls"}, 3.0), 0.0)
        if nochmal or not lebt:
            self.antwort(T("zeigdich.neu" if b.wieder("Nutzer sieht sie nicht") else "zeigdich.geht_nicht"))
            return True
        a = self.augen
        l, o, br, h = a.schirm(a.zeiger_schirm())
        self.werkzeuge.buehne_auf(self.werkzeuge._als_abbild((l, o, br, h)))
        b.sende({"art": "schlaf", "an": False})
        b.sende({"art": "flieg", "x": l + br // 2, "y": o + h // 2})
        self.antwort(T("zeigdich.hier"))
        return True

    def _ordner_gelesen(self, fertig: bool, o) -> None:
        if self.ohnemodi.unterlagen.von_selbst and self.beschaeftigt():  # die Antwort steht schon in der Blase
            return
        self.blase(T("ordner.gelesen", name=o.name, dateien=len(o.dateien), seiten=len(o.seiten)) if o.dateien else T("ordner.leer", name=o.name))

    def _ruht(self) -> bool:
        """Das Kontingent ist leer: bis zum nächsten Auftrag, der gelingt, oder bis er über die API oder lokal geht."""
        return bool(getattr(self, "_kontingent", False)) and getattr(self, "weg", "") == "abo"

    def _modus_pruefen(self) -> None:
        """Was die Figur bei sich trägt: Mappe im Ordner-Modus, kleine Tropfen je Helfer, Mond bei leerem Kontingent. Aus dem, was wirklich ist, wie der
        Zustand; gesendet wird nur eine Änderung."""
        helfer = getattr(getattr(self, "_leiter", None), "_eigene", None) or ()
        jetzt = {"ordner": bool(getattr(getattr(self, "ordner", None), "an_ist", False)), "schwarm": len(helfer), "ruht": self._ruht()}
        if jetzt != getattr(self, "_modus", {"ordner": False, "schwarm": 0, "ruht": False}):
            self._modus = jetzt
            self.buehne.sende({"art": "modus", **jetzt})
        aussehen = self._aussehen_jetzt()
        if aussehen != getattr(self, "_aussehen", {"fable": False, "stufe": 0, "schlaeft": False}):
            self._aussehen = aussehen
            self.buehne.sende({"art": "aussehen", **aussehen})

    def _aussehen_jetzt(self) -> dict:
        """Wie die Figur aussieht, solange nichts anderes gilt (web/figuren.js): goldenes Licht mit dem teuersten Modell, wie stark sie beim Denken
        wabert (0 bis 4, je gründlicher er denkt; lokal gibt es keine Stufen), und ob er schläft (dann kein Stoppschild)."""
        gehirn, lokal = self.k["gehirn"], getattr(self, "weg", "") == "lokal"
        return {"fable": not lokal and "fable" in str(gehirn.get("modell", "")), "schlaeft": bool(self.figur.schlaeft),
                "stufe": 0 if lokal else tempo.rang(self.denkwahl().stufe)}

    # -- Persistent-Modus -------------------------------------------------------------------------------------------------------
    def persistent(self) -> bool:
        """Nur als Schalter an. "Hör nicht auf, bis es klappt" heisst dranbleiben, mit Grenzen (lang.py)."""
        return konfigmodul.persistent(self.k)

    def _grenzenlos(self) -> bool:
        """Gilt der Modus für den laufenden Auftrag? Nur, wenn er mit Sprechtaste oder getippt kam: Das Weckwort kann auch ein Video sagen."""
        return self.persistent() and (getattr(self, "_auftrag_mit_taste", False) is True or self._bleibt_dran)

    _bleibt_dran = False  # er sagte während eines solchen Auftrags etwas dazu: Der läuft weiter, hat aber die Rechte der Taste nicht mehr

    def _persistent_zeigen(self, nr: int = 0, usd: float = 0.0) -> None:
        """Die Figur sieht anders aus, solange er an ist, und zeigt beim Arbeiten, wie oft er schon angesetzt hat."""
        text = "" if not nr else T("persistent.schild", nr=nr) + (f" · {usd:.2f} USD" if usd >= 0.01 and self.weg == "api" else "")
        self.buehne.sende({"art": "persistent", "an": self.persistent(), "text": text})

    def persistent_modus(self, an: bool, mit_taste: bool = True) -> str:
        """Fester Befehl "Persistent-Modus an" / "aus", auch im Menü; gemerkt in [dauer] immer. Gibt den Satz für den Nutzer. "Aus" beendet ihn
        auch für den laufenden Auftrag. Ohne Taste nur für diesen: Er verliert ihre Rechte, die Einstellung bleibt (ein Video soll sie nicht ändern)."""
        if not an:
            lief = self._grenzenlos()
            if not mit_taste:
                self._auftrag_mit_taste, self._bleibt_dran = self._auftrag_mit_taste and not lief, False
                self._persistent_zeigen()
                if not self.persistent():
                    return T("persistent.aus")
                return T("persistent.aus_jetzt") if self.beschaeftigt() else T("nur_taste.einstellung", weck=self.weckname())
        self.k.werte.setdefault("dauer", {})["immer"] = an
        if not konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "dauer", "immer", an):
            sag(T("kon.tabelle_fehlt", tabelle="dauer"))
        self.protokoll.schreibe("einstellung", art="persistent", wert=an)
        self._persistent_zeigen()
        return T("persistent.aus") if not an else T("persistent.an") + (" " + T("persistent.lokal") if self.weg == "lokal" else "")

    def _staerker(self, an: bool) -> None:
        """Kommt ein persistenter Auftrag nicht voran, denkt er dafür eine Stufe gründlicher; danach gilt wieder Ihre Einstellung."""
        from .weiche import STUFEN
        g = self.k["gehirn"]
        if an:
            self._denken_vorher = getattr(self, "_denken_vorher", None) or g["gruendlichkeit"]
            i = STUFEN.index(g["gruendlichkeit"]) if g["gruendlichkeit"] in STUFEN else 0
            g["gruendlichkeit"] = STUFEN[min(i + 1, len(STUFEN) - 1)]
        elif getattr(self, "_denken_vorher", None):
            g["gruendlichkeit"], self._denken_vorher = self._denken_vorher, None

    def _anwesend(self) -> bool:
        """Hat der Nutzer in den letzten zwei Minuten etwas gesagt oder getippt? Nur dann darf im Persistent-Modus ein Countdown laufen."""
        return time.monotonic() - getattr(self, "_zuletzt_da", -1e9) < 120

    def _an_hirn(self, text: str, markierung=None):
        """Ein Auftrag an Claude. Ist es ein langer, im Persistent-Modus oder auf Wunsch bleibt er dran (lang.py)."""
        return self.lang.auftrag(text, markierung, self._soll_dranbleiben)

    _soll_dranbleiben = False  # verlangte er schon in diesem Satz, dass er nicht aufhört? Mit Taste, getippt oder mit dem Weckwort (dann ohne die Rechte der Taste)

    def _bleib_dran(self, text: str, angehalten: bool = False) -> bool:
        """"Bleib dran" nach dem Ende eines Auftrags: Er geht dort weiter, wo er aufhörte (lang.weitermachen), mit den Rechten dieses Satzes. angehalten: der liegen
        gebliebene, auch nach einem Neustart ("Langer Auftrag weiter")."""
        if (davor := self.lang.letzter(angehalten)) is None:
            self.antwort(T("dauer.keiner" if angehalten else "lang.woran"))
            return True
        self.hand.loslassen()
        self._eigenes_fenster_weg()
        self.schirm_melden()
        self._wahl = self._denkwahl_fuer(davor[0])  # so gründlich, wie es der Auftrag verlangte, nicht "Bleib dran"
        self.werkzeuge.gerade.beginne(davor[0])
        self.dauert_es(T("dauer.weiter"))
        if (e := self.lang.weitermachen(text, angehalten)) is not None:
            self.protokoll.schreibe("auftrag", art=e.art, runden=e.runden, usd=e.usd, sekunden=e.sekunden)
            self._ende_zeigen(e.art, e.text)
        return True

    def _dauer(self, text: str, ziel: str, weiter: bool) -> None:
        """"Langer Auftrag" ohne Ziel, mit dem lokalen Modell oder "weiter". Mit Ziel ist es ein Auftrag, an dem er dranbleibt (auftrag)."""
        if self.weg == "lokal":  # das lokale Modell kennt `stand` nicht und ist dafür zu schwach
            self.antwort(T("dauer.lokal"))
        elif weiter:
            self._bleib_dran(text, angehalten=True)
        else:
            self.antwort(T("dauer.was"))

    # -- Zuhören: nur auf "Morph" oder immer -------------------------------------------------
    def immer(self) -> bool:
        """Modus "immer": jeder gesprochene Satz ist ein Auftrag, ohne "Morph"."""
        return self.k["ohr"].get("modus", "morph") == "immer"

    def _nur_karte_ohne_taste(self) -> bool:
        """[freigabe] countdown_nur_mit_taste (Vorgabe an) und der laufende Auftrag kam weder mit gehaltener Sprechtaste noch
        getippt, also über das Weckwort (das auch ein Video sagen kann)."""
        if self.alltag.nachgeholt:  # vorgemerkt und erst jetzt ausgeführt: Der Nutzer sieht vielleicht nicht mehr zu
            return True
        return konfigmodul.countdown_nur_mit_taste(self.k) and getattr(self, "_auftrag_mit_taste", False) is not True

    def streng(self) -> bool:
        """Für Werkzeuge._leicht: Sieht der Nutzer vielleicht nicht zu, oder kann jemand anderes mitreden? Dann bleibt jede Karte, wie sie immer war:
        "abschicken" statt "Ja", und danach die Bedenkzeit. Lange Aufträge und Persistent-Modus, Abläufe mit einem Ja, "Hör immer zu", Vorgemerktes, Chats."""
        d = getattr(self, "dauer", None)
        return bool(d is not None and (d.laeuft or d.selbst and not self._anwesend())) or self.fremde()  # selbst: ein gewöhnlicher Auftrag, der länger wurde. Solange er zusieht, ändert das nichts

    def fremde(self) -> bool:
        """Dasselbe ohne die langen Aufträge: Die beginnt nur der Nutzer selbst, mit Taste oder getippt, und welche Befehle er darin nannte, gilt auch dort."""
        return bool(self.immer() or self.alltag.nachgeholt or self.chat.karten() or getattr(getattr(self, "werkzeuge", None), "erlaubnis", None) is not None)

    def darf_ohne_taste(self) -> bool:
        """Für Werkzeuge._geht_ohne_taste: nie in einem langen Auftrag, einem verbundenen Chat, einem Ablauf mit einem Ja und nie für Vorgemerktes. "Hör immer zu" stört nicht,
        denn das Weckwort braucht es auch dort."""
        d = getattr(self, "dauer", None)
        return not (d is not None and d.laeuft or self.alltag.nachgeholt or self.chat.karten())

    def _ja_mit_namen(self, text: str, eigen: bool) -> bool | None:
        """"Morph, mach es trotzdem" zu einer wartenden Karte, ohne Sprechtaste. True: Es gilt. None: Es war so gemeint, aber am PC läuft etwas, das es gesagt haben könnte; er hat
        gesagt, was hilft. False: kein solcher Satz. Muss gesagt worden sein, während genau diese Karte schon stand, und nie von der eigenen Stimme."""
        from .weiche import ja_mit_namen, ohne_weckwort
        f = self.freigabe
        rest = ohne_weckwort(text, self.k["ohr"]["weckwoerter"])
        if eigen or rest is None or not ja_mit_namen(rest) or getattr(f, "geht_ohne_taste", False) is not True or self.mund.spricht.is_set() or self.ohr is None or self.ohr.hallt():
            return False
        von = getattr(self.ohr, "begonnen", {}).get(getattr(self, "_satz_nr", None))
        if von is None or von < getattr(f, "seit", 1e9):
            return False
        ton, programm = f.horcher.seit(von)
        self.protokoll.schreibe("ja_ohne_taste", ton=ton, programm=programm, fehler=getattr(f.horcher, "fehler", ""))
        if ton in ("still", "musik") or ton == "titel" and not getattr(f, "hinaus", True):  # nur dem Titel nach Musik: Das könnte die Seite selbst behaupten
            return True
        taste = f.tastenname
        name = programm.removesuffix(".exe").capitalize()
        self.mund.sage(T("karte.ton", programm=name, taste=taste) if ton in ("ton", "titel") else T("karte.ton_unklar", taste=taste))
        return None

    def nur_karte(self) -> bool:
        """Für Werkzeuge.countdown_gilt: True heisst wartende Karte statt Countdown. Im Modus "Hör immer zu" immer (ein
        mitgehörter Satz darf nie nach 3 s ohne Ja absenden oder löschen), sonst nach _nur_karte_ohne_taste."""
        d = getattr(self, "dauer", None)
        lange = d is not None and d.dran and not ((d.modus or d.selbst) and self._anwesend() and not d.stand.nein)  # der Nutzer ist nicht da: nie ohne sein Ja
        mit_ja = getattr(getattr(self, "werkzeuge", None), "erlaubnis", None) is not None  # auch für seine Helfer: Was nicht unter das Ja fällt, wartet
        return lange or mit_ja or self.immer() or self._nur_karte_ohne_taste() or self.chat.karten()

    def zuhoermodus(self, modus: str) -> str:
        """Für den festen Befehl "Hör immer zu" / "Nur noch auf Morph". Gibt den Satz für den Nutzer."""
        self.k["ohr"]["modus"] = modus
        konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "ohr", "modus", modus)
        self.protokoll.schreibe("einstellung", art="ohr", wert=modus)
        if modus == "immer" and self.ohr is not None:
            self.ohr.zuhoeren.set()
            self.figur.schlafen(False)
        self._rand_pruefen()
        return T("ohr.immer" if modus == "immer" else "ohr.weckwort", weck=self.weckname())

    def weckname(self) -> str:
        """Das erste Weckwort, wie man es sagt ("Morph"), für Sätze."""
        weck = [str(w) for w in self.k["ohr"].get("weckwoerter") or [] if str(w).strip()]
        return weck[0].capitalize() if weck else "Morph"

    def _rand_pruefen(self) -> None:
        """Magenta-Rand auf der Bühne, solange er im Modus "immer" wirklich zuhört; leiser, solange er selbst spricht."""
        an = bool(self.immer() and self.ohr is not None and self.ohr.zuhoeren.is_set() and not self.figur.schlaeft)
        jetzt = (an, an and self.mund.toent.is_set())
        if jetzt != getattr(self, "_rand", None):
            self._rand = jetzt
            self.buehne.sende({"art": "rand", "an": jetzt[0], "leise": jetzt[1]})

    def _anordnen(self, b) -> bool:
        """Fester Befehl "Chrome links und VS Code rechts" / "Chrome left, Notepad right": beide auf EINEN Bildschirm (den
        Arbeitsbildschirm, sonst den unter der Maus), je eine Hälfte. Fehlt ein Fenster, öffnet er das Programm und wartet
        höchstens 6 s; findet er es dann nicht, übernimmt Claude. Sagt immer, was geschah."""
        from . import ordnen as o
        fenster = []
        for name in b.teile:
            f = self.haende.finde_fenster(name)
            if f is None and self.apps.finde(name):
                self.apps.oeffne(name)
                for _ in range(30):  # bis das Fenster da ist, höchstens 6 Sekunden
                    if self.stopp.is_set():
                        self.antwort(T("angehalten"))
                        return True
                    time.sleep(0.2)
                    if (f := self.haende.finde_fenster(name)):
                        break
            if f is None:
                self.antwort(T("anordnen.weg", name=_gross(name)))
                return False
            fenster.append(f)
        self.hand.loslassen()
        monitore = self.haende.monitore()
        schirm = self.werkzeuge.fester_schirm(monitore)
        if schirm is None:
            schirm = o.schirm_von(monitore, *self.hand.cursor())
        self.werkzeuge.ordne_fenster(fenster, "nebeneinander", schirm, monitore)
        self.antwort(T("anordnen.fertig", links=_gross(b.teile[0]), rechts=_gross(b.teile[1])))
        return True

    def arbeitsschirm(self, wahl: str) -> str:
        """Fester Befehl "Arbeite auf dem linken Bildschirm" (auch im Menü der App), gemerkt in [augen] bildschirm: Bilder,
        Bühne, neue Fenster und Anordnen auf diesem Bildschirm; "maus" wie bisher. Die Bühne wechselt sofort."""
        teil = self.k.werte.get("augen")
        if not isinstance(teil, dict):
            teil = self.k.werte["augen"] = {}
        teil["bildschirm"] = wahl
        konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "augen", "bildschirm", wahl)
        self.protokoll.schreibe("einstellung", art="arbeitsschirm", wert=wahl)
        if not self.beschaeftigt():
            try:
                self.schirm_melden()
            except Exception as e:  # die Bühne kommt sonst beim nächsten Auftrag
                self.protokoll.schreibe("fehler", name="arbeitsschirm", grund=repr(e)[:200])
        return T(f"schirm.{wahl}") if f"schirm.{wahl}" in TEXTE else T("schirm.maus")

    def _ordnen(self, b) -> bool:
        """Fester Befehl "Ordne die Chrome-Fenster nebeneinander", "Kachle alle Fenster auf dem linken Bildschirm",
        "Ordne die Helfer an". Findet er nichts Passendes, versucht es Claude."""
        from . import ordnen as o
        from .pfoertner import gesperrt
        art, schirm_wort, *namen = b.teile
        self.hand.loslassen()
        monitore = self.haende.monitore()
        maus = self.hand.cursor()
        schirm = o.schirm_wort(monitore, schirm_wort, maus) if schirm_wort else None
        alle = [f for f in self.haende.fenster() if not gesperrt(f.prozess, f.titel, self.k.regeln)]
        if namen == ["helfer"]:
            hwnds = set(getattr(self._leiter, "fenster_hwnds", lambda: [])()) if self._leiter else set()
            fenster = [f for f in alle if f.hwnd in hwnds]
            if not fenster:
                self.antwort(T("schwarm.keine_fenster"))
                return True
            if schirm is None:
                schirm = self.werkzeuge.fester_schirm(monitore)  # Arbeitsbildschirm gewählt: dort, wie beim Start des Schwarms
            schirm = o.anderer_schirm(monitore, *maus) if schirm is None else schirm
        else:
            if schirm is None and not namen:
                schirm = self.werkzeuge.fester_schirm(monitore)  # Arbeitsbildschirm gewählt: dort
            if schirm is None and not namen:
                schirm = o.schirm_von(monitore, *maus)  # "alle Fenster": die auf dem Bildschirm, auf dem der Nutzer gerade ist
            fenster = o.waehle(alle, namen, monitore, schirm)
        if not fenster:
            return False
        self._fest_zeile = True
        sag(T("kon.fest", satz=uebersetze(self.werkzeuge.ordne_fenster(fenster, art, schirm, monitore))))
        self.blase(T("blase.angeordnet", n=len(fenster), art=T(f"ordnen.{art}") if f"ordnen.{art}" in TEXTE else art))
        return True

    def satz(self, text: str, mit_taste: bool, erkennung_s: float = 0.0, eigen: bool = False, satzende: float | None = None,
             wie: str = "", nr=None) -> None:
        """satzende: wann der Nutzer aufhörte zu sprechen (Uhr time.monotonic, vom Ohr); getippt None. wie: wie das Ohr das
        Endergebnis bekam (mitschrift: schon beim Sprechen erkannt, ganz: nach dem Satzende ganz erkannt)."""
        from .weiche import ohne_aeh
        text = ohne_aeh(text)
        with self._satz_sperre:  # Ohr und Tastatur rufen aus zwei Fäden
            self._satz_von = time.monotonic() if satzende is None else satzende
            try:
                if self.zurueckgenommen():  # erst jetzt erkannt
                    self.kein_satz(nr)
                    return
                self._satzende_jetzt, self._satz_wie, self._satz_nr = satzende, wie, nr  # Messgrösse bis_aktion_s; nr: Aufnahme
                self._satz(text, mit_taste, erkennung_s, eigen)
            finally:
                self._satz_von = float("inf")
            s = getattr(self, "_stoppuhr", None)
            if s is not None and s.get("laeuft") and s.get("nr") == nr and not s.get("auftrag"):
                self._stoppuhr_zeigen("bereit")  # aus dem Satz wurde kein Auftrag (fester Befehl, nicht an ihn gerichtet)

    _stopp_um = -1e9  # wann er zuletzt die Stopptaste drückte oder ein früh erkanntes "Stopp" zu sagen begann
    _satz_von = float("inf")  # wann er den Satz zu Ende sagte, der gerade verteilt wird

    def zurueckgenommen(self) -> bool:
        """Kam die Stopptaste nach dem Satz, der gerade verteilt wird? Bis er erkannt und verstanden ist, vergeht rund eine Sekunde. Dann läuft noch nichts, das
        anhalten könnte, und gemeint ist genau er."""
        if self._stopp_um <= self._satz_von:
            return False
        self.protokoll.schreibe("ignoriert", grund="vor dem Stopp gesagt")
        return True

    def konsole(self) -> None:
        """Getippte Zeilen im Dirigent-Fenster gelten wie Gesprochenes mit Taste: Aufträge und "abschicken"."""
        for zeile in sys.stdin:
            if zeile.strip():
                try:
                    self.satz(zeile.strip(), True)
                except Exception as e:
                    self.protokoll.schreibe("fehler_satz", grund=repr(e)[:300])
                    sag(T("kon.fehler", fehler=repr(e)))
        if __import__("os").environ.get("DIRIGENT_APP_PID", "").isdigit():  # die App ist weg (abgestürzt, abgeschossen): Ohne sie hörte er unsichtbar weiter, neben dem nächsten
            self.beenden()

    @in_seiner_sprache
    def _satz(self, text: str, mit_taste: bool, erkennung_s: float = 0.0, eigen: bool = False) -> None:
        from .weiche import Befehl, FENSTERTEILE, ab_weckwort, halluzination, ist_dauer, ohne_weckwort, verstehe
        ende = getattr(self, "_satzende_jetzt", None)
        gerufen = not mit_taste and self._spricht_nr is not None and self._spricht_nr == getattr(self, "_satz_nr", None)  # sein Name fiel schon mitten im Satz
        wartet = getattr(self.mund, "wartet", False)
        self._spricht_nr, self._gerufen_bis = None, 0.0
        if gerufen and ohne_weckwort(text, self.k["ohr"]["weckwoerter"]) is None:  # davor war noch er selbst zu hören
            text = ab_weckwort(text, self.k["ohr"]["weckwoerter"]) or text
        self._mit_taste_jetzt = mit_taste is True  # für auftrag(): Countdown nur mit Taste (countdown_nur_mit_taste)
        self.protokoll.schreibe("satz", taste=mit_taste, erkennung_s=erkennung_s, laenge=len(text), eigen=eigen,
                                **({"seit_satzende_s": round(time.monotonic() - ende, 2), "wie": getattr(self, "_satz_wie", "")}
                                   if ende is not None else {}))
        from .weiche import STOPP, norm
        if norm(ohne_weckwort(text, self.k["ohr"]["weckwoerter"]) or text) in STOPP:
            nr, wann = getattr(self, "_frueh_stopp", (None, -1e9))
            if nr is not None and nr == getattr(self, "_satz_nr", None) and time.monotonic() - wann < FRUEH_STOPP_GILT_S:
                self.protokoll.schreibe("ignoriert", grund="Stopp schon aus dem Mitgeschriebenen")  # nicht zweimal "Gestoppt"
                return
            self.notstopp()  # auch während einer offenen Karte
            return
        if self.alltag.stopp_und(text, mit_taste, eigen):  # "Stopp, nimm die andere Vorlesung"
            return
        if getattr(self, "aufnahme", None) is not None and not eigen:  # "Fertig" und "Verwerfen" nur mit Taste oder Weckwort: Das sagt auch ein Video
            from .weiche import AUFNAHME_FERTIG, AUFNAHME_WEG
            rest = ohne_weckwort(text, self.k["ohr"]["weckwoerter"])
            if norm(rest or text) in AUFNAHME_FERTIG | AUFNAHME_WEG:
                if mit_taste or rest or time.monotonic() < getattr(self, "_wach_bis", 0):
                    self._aufnahme_satz(rest or text)
                else:
                    self.blase(T("ablauf.fertig_wie", weck=self.weckname()))
                return
            if verstehe(text, weckwoerter=self.k["ohr"]["weckwoerter"]).art == "stopp":
                self.notstopp()
                return
        if self._beenden_satz(text, mit_taste, eigen):  # vor Karte und laufendem Auftrag: geht auch, wenn er hängt
            return
        if self._fuehrung_hoert(text, mit_taste, eigen):
            return
        if self._countdown_hoert(text, mit_taste, eigen, erkennung_s):
            return
        immer = self.immer() and not mit_taste
        toent = self.mund.spricht.is_set() and not wartet  # sein Satz wartet noch, bis der Nutzer ausgeredet hat: Dann ist es sicher nicht die eigene Stimme
        if immer and (eigen or toent) and not gerufen:
            # Modus "immer": Was er hört, während er selbst spricht (oder kurz danach), ist wohl seine eigene Stimme. Nur
            # "Stopp" (oben) gilt dann, sonst gäbe er sich selbst Aufträge. Die Sprechtaste unterbricht wie immer.
            self.protokoll.schreibe("ignoriert", grund="eigene Stimme")
            return
        if self.mund.spricht.is_set():
            if not mit_taste and ohne_weckwort(text, self.k["ohr"]["weckwoerter"]) is None and (toent or not immer and time.monotonic() > getattr(self, "_wach_bis", 0)):
                return  # während er spricht zählt nur, was mit "Morph" beginnt: sonst hört er sich selbst
            self.verstummen()  # Unterbrechen: "Morph, ..." oder Sprechtaste
        if mit_taste:  # nur das zeigt sicher, dass der Nutzer da ist; ein Satz ohne Taste kann vom Fernseher kommen
            self._zuletzt_da = time.monotonic()
        if self.freigabe.offen:
            from .weiche import bremst, freigabe_wort
            if not mit_taste and (ja := self._ja_mit_namen(text, eigen)) is not False:
                if ja:
                    self.freigabe_post.put(("abschicken", True, erkennung_s))
                return
            if not (mit_taste or bremst(text) or freigabe_wort(text)) and ohne_weckwort(text, self.k["ohr"]["weckwoerter"]) is None:
                self.protokoll.schreibe("ignoriert", grund="Gespräch während einer Karte")  # sonst sagt er zu jedem Satz im Zimmer "Nicht verstanden"
                return
            # langsam erkannt, oder die Taste war schon gedrückt, als diese Karte kam: Dieses "abschicken" galt nicht ihr
            von = getattr(self.ohr, "begonnen", {}).get(getattr(self, "_satz_nr", None), ende)
            alt = von is not None and von < getattr(self.freigabe, "seit", -1e9)
            self.freigabe_post.put((ohne_weckwort(text, self.k["ohr"]["weckwoerter"]) or text, mit_taste and not alt, erkennung_s))
            return
        direkt = mit_taste or time.monotonic() < getattr(self, "_wach_bis", 0)  # sicher an ihn gerichtet
        self._mit_weckwort = False
        if not mit_taste:
            rest = ohne_weckwort(text, self.k["ohr"]["weckwoerter"])
            self._mit_weckwort = rest is not None
            direkt = direkt or rest is not None
            if rest is None:
                if not immer and (eigen or time.monotonic() > getattr(self, "_wach_bis", 0)):
                    return  # nicht an ihn gerichtet, oder der Nachhall seiner eigenen Rückfrage
                rest = text
            elif not rest:
                self._wach_bis = self._gerufen_bis = time.monotonic() + 8  # nur "Morph": der nächste Satz gilt, die Figur hört 8 s lang zu
                self.figur.wach(8)
                return
            text = rest
        if getattr(self, "_wach_bis", 0):
            self._wach_bis = 0
            self.figur.wach_aus()
        if mit_taste and self.ohr and (self.k["ohr"]["immer_zuhoeren"] or self.immer()):
            self.ohr.zuhoeren.set()  # die Taste weckt ihn auch aus dem Schlaf
        if mit_taste:
            self.figur.schlafen(False)
        if getattr(self, "aufnahme", None) is not None:  # Erklärungen nur mit Taste: Ein Video könnte sonst in den Ablauf hineinreden
            if mit_taste:
                self._aufnahme_satz(text)
            return
        if mit_taste and self.umkreise.hat() and ist_dauer(text):  # sonst liefe er als gewöhnlicher Auftrag
            self.umkreise.nimm()
        if mit_taste and self.umkreise.hat():
            from . import markierung
            rechteck = markierung.rechteck(self.umkreise.nimm(), self.augen.schirm())
            if rechteck:
                text = markierung.frage(text)
                sag(T("kon.markierung", text=text))
                if self.beschaeftigt():
                    self._noch_dran()
                else:
                    self.auftrag(text, None, rechteck)
                return
        if direkt and not self.beschaeftigt():  # während er arbeitet, meint "Nochmal" den laufenden Auftrag: Das klärt sich, wenn es drankommt
            if bewegung.befehl(self, Befehl("frei", text), text).art == "frei":  # "Run it again" vor einem Modell, das steht: Es soll laufen
                text = self.nochmal.hoere(text, self.k["ohr"]["weckwoerter"])
        b = verstehe(text, lambda n: self.apps.finde(n) is not None or (n not in FENSTERTEILE and self.haende.finde_fenster(n) is not None),
                     self.k["ohr"]["weckwoerter"])
        b = bewegung.befehl(self, b, text)  # "Lass es laufen", und an der Tafel steht etwas, das laufen kann
        if b.art == "raum" and not self.werkzeuge.modell_da(*b.teile):  # kein Modell auf der Tafel: "Von oben" oder "Dreh es" meint etwas anderes
            b = type(b)("frei", text)
        if b.art == "tafel" and b.teile[0] == "es" and not self.werkzeuge.tafel_steht():  # "Zeig es links", und keine Tafel steht da
            b = type(b)("frei", text)
        if b.art == "kopie" and not self.werkzeuge.zeichnung_da(b.teile[0]):  # "Mach ein Bild davon", und es steht nichts da
            b = type(b)("frei", text)
        b = self._weg_oder_hell(b, text)
        if b.art == "frei":
            from .tafel import farbwunsch
            from .weiche import dreh_tempo, farbe_befehl
            if (tempo := dreh_tempo(norm(text), nur=True)) and time.monotonic() - self.werkzeuge.gedreht < 20 and self.werkzeuge.modell_da("drehe"):  # "Dreh es", und dann nur "Langsamer"
                b = type(b)("raum", text, ("drehe", tempo))
            if (farbe := farbe_befehl(norm(text))) and self.werkzeuge.faerbbar(farbe[0]):  # "Mach die Hefe rot", und an der Tafel steht genau eine
                b = type(b)("farbe", text, farbe)
                if ersatz := farbwunsch(norm(text))[2]:  # "lila" hat die Tafel nicht
                    self.blase(T("farbe.statt", wort=ersatz, farbe=T(f"farbe.{farbe[1]}")))
        b = zettelmodul.befehl(self, b, text, mit_taste)  # "Haken bei Milch", "Streich den zweiten", "Zeig mir deine Schritte"
        b = sofort.gilt(self, b, text, direkt)  # "Scroll runter", "Geh zu Chrome": ohne Claude, wenn er gerade nichts anderes meinen kann
        b = self.ohnemodi.deute(b, text)  # "Leg die Vorlesung ab wie immer": ein gelernter Ablauf, ohne ihn so zu nennen
        if immer and b.art in ("frei", "leer", "dank") and (len(text.split()) < 2 and not self.alltag.erwartet_antwort() or halluzination(text)):  # auf eine Rückfrage genügt "Ja"
            # Modus "immer": Ein einzelnes Wort ist meist kein Auftrag (Husten, "ähm", "ja"), und Whisper erfindet bei
            # Rauschen Sätze wie "Untertitel im Auftrag des ZDF". Feste Befehle ("Stopp", "schlaf") gelten trotzdem.
            self.protokoll.schreibe("ignoriert", grund="zu kurz" if len(text.split()) < 2 else "Erkennung erfunden", laenge=len(text))
            return
        sag(f"> {text}")
        if self._plan_hoert(b, text, mit_taste, ende):
            return
        if b.art not in ("stopp", "tafel", "raum", "farbe", "kopie") and not self.alltag.meint_angebot(text) and self.chat.nimmt(b, text, mit_taste):
            return  # Antwort auf "Welcher Chat?" oder ein Satz für den Chat, der gerade zuhört
        if self.alltag.nimmt(b, text, mit_taste, direkt):  # vorgemerkt, angeboten oder gleich beantwortet
            return
        self.nochmal.fest(b, text)
        if b.art == "stopp":
            self.notstopp()
        elif b.art in ("tafel", "raum", "farbe"):  # auch mitten in der Erklärung: Sie bleibt bei diesem Schritt, bis er "Weiter" sagt
            self.werkzeuge.verweile()
            self.fest(b)
            self.werkzeuge.dazwischen.clear()
        elif self.kopiert_nebenbei(b):  # in einem eigenen Faden: Ein Foto kann warten müssen, und "Stopp" soll er dabei hören
            threading.Thread(target=textmodul.mitnehmen(self.fest), args=(b,), daemon=True).start()
            self.werkzeuge.dazwischen.clear()
        elif self.beschaeftigt():
            self._noch_dran(direkt)
        elif b.art == "leer":
            pass
        elif not mit_taste and self.alltag.gesperrt(b):
            # Umstellen und Schliessen nur mit gehaltener Sprechtaste, getippt oder im Menü, nie über das Weckwort allein (das
            # kann auch ein Video sagen). Nie an Claude weiterreichen, der würde es sonst selbst versuchen.
            self.protokoll.schreibe("ignoriert", grund=f"{b.art} ohne Taste")
            self.antwort(T("zahlwoerter.nur_taste") if b.art == "zahlwoerter" else
                         T({"schliessen": "nur_taste.schliessen", "dauer": "nur_taste.dauer", "persistent": "nur_taste.persistent", "chat": "nur_taste.chat"}.get(b.art, "nur_taste.einstellung"), weck=self.weckname()))
        elif b.art == "chat":
            self.chat.befehl(b)
        elif b.art in ("ordner", "ablauf", "gewohnheit"):
            self._wissen(b, text)
        elif b.art == "zettel" and b.teile[0] in ("weg", "zurueck"):
            self.auftrag(text, b)  # gibt es keinen solchen Zettel, ist vielleicht etwas anderes gemeint: dann Claude
        elif b.art in ("wischen", "zettel", "schlaf", "weiter", "kosten", "kontingent", "speicher", "persistent", "weg", "modell", "schnell", "konto", "denken", "schwarm_zu", "ohr", "stoppuhr",
                       "schwarm_weg", "schwarm_modell", "videomodus", "zahlwoerter", "arbeitsschirm", "mikrofon", "aussehen"):
            self.fest(b)
        else:
            from .gewohnheiten import ist_korrektur, merke_korrektur
            verlauf = getattr(getattr(self, "hirn", None), "verlauf", None)
            if mit_taste and b.art == "frei" and verlauf and ist_korrektur(text) and getattr(self, "_korrekturen", None) is not None:
                merke_korrektur(self._korrekturen, str(verlauf[-1][1]), str(verlauf[-1][2]), self.werkzeuge.getan, text)
                self.protokoll.schreibe("korrektur")
            self.auftrag(text, b if b.art != "frei" else None)

    def _weg_oder_hell(self, b, text: str):
        """"Mach das weg" ohne eine Zeichnung meint etwas im Fenster, also Claude; steht eine da, heisst auch "Kannst du das wegmachen?" wischen. "Dunkel" gilt der Tafel, wenn
        eine dasteht oder eben davon die Rede war."""
        from .weiche import DAS_WEG, WISCHWORT, bloss_aussehen, norm, ohne_weckwort
        if b.art not in ("frei", "wischen"):
            return b
        w, rest = getattr(self, "werkzeuge", None), ohne_weckwort(text, self.k["ohr"]["weckwoerter"]) or text
        t = norm(rest)
        if w is None:
            return b
        if b.art == "wischen":
            zettel = getattr(self, "zettel", None)
            leer = time.monotonic() - self._gewischt > 20 and not getattr(w, "zeichnungen", ()) and not (zettel is not None and zettel.zettel and zettel.sichtbar) and not WISCHWORT.search(t)
            return type(b)("frei", text) if leer else b
        if getattr(w, "zeichnungen", ()) and DAS_WEG.match(t):
            return type(b)("wischen", text)
        if (ton := bloss_aussehen(rest)) and (time.monotonic() - self._aussehen_seit < 120 or w.tafel_steht() and not self.alltag.beantwortet(rest)):  # "Welche Farbe, hell oder dunkel?" fragte Claude
            return type(b)("aussehen", text, (ton,))
        return b

    def _countdown_hoert(self, text: str, mit_taste: bool, eigen: bool, erkennung_s: float) -> bool:
        """Läuft gerade etwas von selbst ab, zählt dafür jeder verständliche Satz, auch ohne Taste und Weckwort und auch einer in die eigene Stimme
        hinein (Ohr.ins_wort): Anhalten macht nur sicherer. Was nur die eigene Stimme ist, zählt nicht, ausser ein kurzes "Nein" oder "Warte", seit er
        zählt: Mit Headset klingt so nur der Nutzer, der in eine Ansage hineinspricht."""
        from .weiche import bremst, freigabe_wort, ohne_weckwort, unklar
        if mit_taste or getattr(self.freigabe, "zaehlt", False) is not True:
            return False
        satz = ohne_weckwort(text, self.k["ohr"]["weckwoerter"]) or text
        if eigen and getattr(self, "_satz_nr", None) not in getattr(self.ohr, "ins_wort", ()) and not (
                freigabe_wort(satz) in ("nein", "warte") and (getattr(self, "_satzende_jetzt", None) or -1e9) >= getattr(self.freigabe, "seit", 1e9)):
            return False
        if not (bremst(satz) or unklar(satz)):
            return False
        self.freigabe_post.put((satz, False, erkennung_s))
        return True

    def _fuehrung_hoert(self, text: str, mit_taste: bool, eigen: bool) -> bool:
        """Geführter Modus: "weiter", "zurück", "nochmal" und Fragen gehören zum laufenden Schritt, statt "Ich bin noch dran" auszulösen. Die eigene Stimme
        zählt nie; ohne Taste und Weckwort gelten nur die kurzen, eindeutigen Wörter. Was immer geht ("Trenn dich vom Chat"), geht auch hier. Ein Satz ohne
        Taste nimmt dem Auftrag die Rechte der Taste: Heisst er "Mach du das", gibt es danach nur wartende Karten."""
        fuehrung = getattr(getattr(self, "werkzeuge", None), "fuehrung", None)
        if fuehrung is None or not fuehrung.an or self.stopp.is_set() or getattr(self.freigabe, "offen", False):  # nach "Stopp" räumt er noch auf: dann vormerken
            return False
        from .alltag import SOFORT, SOFORT_AUCH
        from .fuehrung import fuehrwort
        from .weiche import ohne_weckwort, verstehe
        rest = ohne_weckwort(text, self.k["ohr"]["weckwoerter"])
        direkt = mit_taste or bool(rest)
        if not direkt and (eigen or self.mund.spricht.is_set()):
            return False
        if self.immer() and not direkt and len(text.split()) > 2:
            from .weiche import halluzination
            direkt = not halluzination(text)
        if direkt and not fuehrwort(rest or text):
            b = verstehe(rest or text, weckwoerter=self.k["ohr"]["weckwoerter"])
            if b.art in SOFORT or (b.art, *b.teile[:1]) in SOFORT_AUCH:
                return False
            if not mit_taste:
                self._auftrag_mit_taste = False  # vor hoert: Danach handelt Claude vielleicht sofort
        if not fuehrung.hoert(rest or text, direkt):
            return False
        self.protokoll.schreibe("fuehrung_gehoert", laenge=len(text))
        return True

    # -- Schneller Start: was das Ohr schon beim Sprechen weiss ------------------------------------
    def teilstueck(self, text: str, mit_taste: bool, eigen: bool, nr) -> None:
        """Vom Ohr (Erkenner-Faden), während der Nutzer noch spricht: das bisher Gehörte. Daraus gibt es genau zwei Dinge, den
        Notstopp und das Vorbereiten des ersten Bildes. Nie Aufträge, nie feste Befehle, nie die Karte ("abschicken"): Die
        gibt es nur aus dem Endergebnis (_satz)."""
        from .weiche import ohne_aeh, ohne_weckwort, stopp_am_anfang
        try:
            text = ohne_aeh(text)
            rest = ohne_weckwort(text, self.k["ohr"]["weckwoerter"])
            if stopp_am_anfang(rest if rest is not None else text):
                self._frueh_stoppen(mit_taste, eigen, nr)
                return
            if rest is not None and not mit_taste and not eigen and (self.beschaeftigt() or self.mund.spricht.is_set()):
                self.gerufen(text, nr, False)
            if self._auftrag_wahrscheinlich(text, rest, mit_taste, eigen):
                self._wahrscheinlich_nr = nr
                self.vorab_bild()
                if mit_taste or rest is not None or not self.immer():  # ohne Taste und Weckwort nur als Antwort auf seine Frage; im Modus "immer" nie: Das kann der Fernseher sein
                    self.voraus(nr)
        except Exception as e:  # nie den Erkenner aufhalten
            self.protokoll.schreibe("fehler_teilstueck", grund=repr(e)[:200])

    def _frueh_stoppen(self, mit_taste: bool, eigen: bool, nr) -> None:
        """Notstopp schon vor dem Satzende. Nie aus der eigenen Stimme: nicht, wenn die Aufnahme während oder kurz nach seiner
        Stimme entstand, und ohne Taste nicht, solange er spricht. Je Aufnahme einmal, und nur, wenn etwas läuft, das anhalten
        kann (Auftrag, Schwarm, Karte); sonst erledigt es das Endergebnis wie bisher."""
        mund = self.mund
        spricht = any(getattr(mund, n, None) is not None and getattr(mund, n).is_set() for n in ("spricht", "toent"))
        if eigen or (spricht and not mit_taste):
            self.protokoll.schreibe("ignoriert", grund="Stopp im Mitgeschriebenen, vielleicht die eigene Stimme")
            return
        if getattr(self, "_frueh_stopp", (None, 0.0))[0] == nr:
            return
        if not (self.beschaeftigt() or getattr(self.freigabe, "offen", False)):
            return
        self._frueh_stopp = (nr, time.monotonic())
        self._stopp_um = getattr(self.ohr, "begonnen", {}).get(nr, self._stopp_um)
        self.protokoll.schreibe("notstopp_frueh", taste=mit_taste)
        self.notstopp()

    def _auftrag_wahrscheinlich(self, text: str, rest, mit_taste: bool, eigen: bool) -> bool:
        """Wird aus diesem Satz wohl ein Auftrag? Sprechtaste, "Morph" vorn, kurz nach "Morph" allein, oder im Modus "immer"
        zwei Wörter, die nicht erfunden aussehen. Nie aus der eigenen Stimme, nie während ein Auftrag läuft oder eine Karte offen ist."""
        from .weiche import halluzination
        if self.beschaeftigt() or getattr(self.freigabe, "offen", False):
            return False
        if mit_taste:
            return True
        if eigen:
            return False
        if rest is not None or time.monotonic() < getattr(self, "_wach_bis", 0):
            return True
        return self.immer() and len(text.split()) >= 2 and not halluzination(text)

    def pause_im_satz(self, mit_taste: bool, eigen: bool, nr) -> None:
        """Vom Ohr-Faden: Der Nutzer macht eine Pause (vielleicht ist der Satz fertig) oder lässt die Sprechtaste los. Ist ein Auftrag
        wahrscheinlich, jetzt das erste Bild machen, während der Erkenner arbeitet. Kehrt sofort zurück."""
        if self.beschaeftigt() or getattr(self.freigabe, "offen", False):
            return
        if mit_taste or (not eigen and (getattr(self, "_wahrscheinlich_nr", None) == nr or self.immer()
                                        or time.monotonic() < getattr(self, "_wach_bis", 0))):
            self.vorab_bild()

    def vorab_bild(self) -> None:
        """Erstes Bild und Fensterlage im Hintergrund vorbereiten (werkzeuge.vorbereiten); der nächste Auftrag nimmt es, wenn
        es frisch ist und sich nichts geändert hat. Aus mit [gehirn] vorab_bild = false."""
        if not self.k["gehirn"].get("vorab_bild", True) or self.beschaeftigt():
            return
        self.werkzeuge.vorbereiten_im_hintergrund()

    # -- Videomodus -------------------------------------------------
    def videomodus(self, an: bool, ansage: bool = False) -> str:
        """Fester Befehl "Videomodus an" / "Videomodus aus", auch im Menü der App; gemerkt in [buehne] videomodus. An: Figur,
        Zeichnungen und Stoppuhr sind in Bildschirmaufnahmen (OBS, Game Bar) zu sehen; vor jedem eigenen Bildschirmfoto
        blendet sich die Bühne kurz aus. Gibt den Satz für den Nutzer."""
        vorhang = getattr(self, "vorhang", None)
        ok = vorhang.schalten(an) if vorhang is not None else not an
        if an and not ok:
            return T("video.geht_nicht")
        self.k.werte.setdefault("buehne", {})["videomodus"] = an
        if not konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "buehne", "videomodus", an):
            sag(T("kon.tabelle_fehlt", tabelle="buehne"))
        self.protokoll.schreibe("einstellung", art="videomodus", wert=an)
        stumm = an and konfigmodul.video_stumm(self.k)  # [buehne] video_stumm: im Video keine Stimme, nur die Sprechblase
        if getattr(self, "mund", None) is not None:
            # ansage (fester Befehl): Der Satz dazu ist noch zu hören, stumm wird er erst danach (fest setzt es)
            self._stumm_danach = bool(ansage and stumm)
            self.mund.stumm = stumm and not ansage
        if an:
            return T("video.an") + (T("video.stumm") if stumm else "")
        return T("video.aus") if ok else T("video.aus_offen")

    _aussehen_seit = _gewischt = -1e9  # wer "Mach das weg" gleich zweimal sagt, meint beide Male die Zeichnung

    def aussehen(self, ton: str) -> str:
        """Fester Befehl "Mach die Tafel hell", auch im Menü: [buehne] aussehen, gemerkt. Gilt sofort, auch für das, was schon dasteht. Gibt den Satz für den Nutzer."""
        self._aussehen_seit = time.monotonic()
        self.k.werte.setdefault("buehne", {})["aussehen"] = ton
        self.buehne.sende({"art": "tafel", "ton": ton})
        if not konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "buehne", "aussehen", ton):
            sag(T("kon.tabelle_fehlt", tabelle="buehne"))
        self.protokoll.schreibe("einstellung", art="aussehen", wert=ton)
        return T(f"aussehen.{ton}")

    def videomodus_jetzt(self, an: bool) -> str:
        """Mitten in einem Auftrag: gilt sofort, auch das Stummsein. Dazu nur ein kurzer Satz in der Blase, sonst redete er sich selbst ins Wort."""
        satz = self.videomodus(an)
        if an and satz != T("video.geht_nicht"):
            satz = T("video.jetzt_stumm" if getattr(self.mund, "stumm", False) else "video.jetzt_an")
        self._zeig_nur(satz)
        return satz

    def _video_hinweis(self) -> None:
        """Beim Start im Videomodus und stumm: in der Konsole und einmal in der Sprechblase sagen, warum nichts zu hören ist
        (Probelauf 21.12. 15:20: "jetzt hör ich nichts mehr")."""
        if (self.k.werte.get("buehne") or {}).get("videomodus") is True and getattr(self.mund, "stumm", False):
            sag(T("video.start"))
            self.blase(T("video.start"))

    def sprache(self, sprache: str) -> str:
        """Fester Befehl "Switch to English" / "Auf Deutsch umstellen": [ohr] sprache, gemerkt in einstellungen.toml. Gilt
        sofort für Erkennung, Ansagen, Bühne und Claude (die Anweisung entsteht je Auftrag neu); ein vorgewärmter Claude Code
        auf dem Abo hat noch die alte Anweisung und wird neu gestartet."""
        from . import texte
        self.k["ohr"]["sprache"], self._sprache_zuletzt = sprache, None
        texte.setze(sprache)
        if not konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "ohr", "sprache", sprache):
            sag(T("kon.tabelle_fehlt", tabelle="ohr"))
        self.protokoll.schreibe("einstellung", art="sprache", wert=sprache)
        s = getattr(self, "_stoppuhr", None)
        if s is not None and not s.get("laeuft"):  # die Stoppuhr steht schon da: Titel und Median neu in der neuen Sprache
            zustand, mehr = s.get("zuletzt") or ("bereit", {})
            self._stoppuhr_zeigen(zustand, **mehr)
        abo = getattr(self, "wege", {}).get("abo")
        if abo is not None:
            abo.anweisung_schreiben()
            abo.verwerfen()
        self.vorwaermen()
        return T(f"sprache.{sprache}")

    def _videomodus_weg(self, grund: str) -> None:
        """Der Vorhang hat den Videomodus wegen eines Fehlers ausgeschaltet (keine Bestätigung vor einem Foto): merken und sagen."""
        self.k.werte.setdefault("buehne", {})["videomodus"] = False
        try:
            konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "buehne", "videomodus", False)
        except OSError as e:
            self.protokoll.schreibe("fehler", name="videomodus_merken", grund=repr(e)[:200])
        sag(T("kon.video_aus", grund=grund))
        if getattr(self, "mund", None) is not None:
            self.mund.stumm = False  # ohne Videomodus spricht er wieder, wie [mund] an sagt
        self.blase(T("blase.videomodus_aus"))

    # -- Stoppuhr für ein Video -------------------------------------------------------------
    def _karte_voll(self):
        """Der Speicher der Grafikkarte ist voll: das kleine Modell für den Prozessor laden, bis zum nächsten Start. Läuft im
        Erkenner-Faden, der so lange wartet. None, wenn auch das nicht geht."""
        modell = self.k["ohr"].get("modell_cpu", "small")
        sag(T("kon.karte_voll", neu=modell))
        self.protokoll.schreibe("grafikkarte_voll", neu=modell)
        try:
            from faster_whisper import WhisperModel
            return WhisperModel(modell, device="cpu", compute_type="int8")
        except Exception as e:
            self.protokoll.schreibe("fehler_modell_cpu", grund=repr(e)[:200])
            return None

    def _erkennung_zu_langsam(self, sekunden: float) -> None:
        """Auf dem Prozessor dauerten zwei Sätze hintereinander zu lange: auf das nächstkleinere Sprachmodell wechseln und es
        merken. Lädt in einem eigenen Faden; bis dahin hört er mit dem alten weiter."""
        from .ohr import kleineres_modell
        neu = kleineres_modell(self.k["ohr"].get("modell_cpu", "small"))
        if neu is None or getattr(self, "_modell_wechsel", False):
            return
        self._modell_wechsel = True

        def laden():
            try:
                sag(T("kon.modell_kleiner", s=f"{sekunden:.0f}", neu=neu))
                from faster_whisper import WhisperModel
                self.ohr.erkenner = WhisperModel(neu, device="cpu", compute_type="int8")
                self.k["ohr"]["modell_cpu"] = neu
                konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "ohr", "modell_cpu", neu)
                self.protokoll.schreibe("einstellung", art="modell_cpu", wert=neu)
                sag(T("kon.modell_kleiner_fertig", neu=neu))
            except Exception as e:  # kein Netz für den Download: das alte Modell bleibt, langsam, aber es geht
                self.protokoll.schreibe("fehler_modell_cpu", grund=repr(e)[:200])
            finally:
                self._modell_wechsel = False
        threading.Thread(target=laden, daemon=True).start()

    def stoppuhr(self, an: bool) -> str:
        """Fester Befehl "Stoppuhr an" / "Stoppuhr aus". Links am Bildschirmrand: die Zeit vom Satzende bis zur ersten Aktion,
        darunter die letzten Aufträge und der Median. Die Zahl ist bis_aktion_s aus Werkzeuge.seit_satzende, dieselbe wie im
        Protokoll. Die Bühne ist von Bildschirmfotos ausgenommen: Claude sieht die Stoppuhr nicht (eine Bildschirmaufnahme
        unter Windows allerdings auch nicht)."""
        self._stoppuhr = {"liste": [], "laeuft": False, "nr": None, "auftrag": False} if an else None
        self.protokoll.schreibe("stoppuhr", an=an)
        if an:
            self._stoppuhr_zeigen("bereit")
            return T("uhr.an")
        self.buehne.sende({"art": "stoppuhr", "an": False})
        return T("uhr.aus")

    def _stoppuhr_zeigen(self, zustand: str, **mehr) -> None:
        import statistics
        s = getattr(self, "_stoppuhr", None)
        if s is None:
            return
        s["laeuft"] = zustand == "laeuft"
        s["zuletzt"] = (zustand, mehr)  # für das Neubeschriften nach einem Sprachwechsel
        werte = [x["s"] for x in s["liste"]]
        median = round(statistics.median(werte), 2) if werte else None
        self.buehne.sende({"art": "stoppuhr", "an": True, "zustand": zustand, "liste": s["liste"][-8:], "anzahl": len(werte),
                           "median": median, "titel": T("uhr.titel", textmodul.grundsprache()),
                           "median_text": T("uhr.median", textmodul.grundsprache(), wert=f"{median:.2f} s", n=len(werte)) if werte else "", **mehr})

    def satz_zu_ende(self, mit_taste: bool, eigen: bool, nr, satzende: float) -> None:
        """Vom Ohr-Faden, sobald eine Aufnahme zu Ende ist (vor dem Erkennen): Ist die Stoppuhr an und ein Auftrag wahrscheinlich,
        läuft sie ab dem Satzende. Kehrt sofort zurück."""
        s = getattr(self, "_stoppuhr", None)
        if s is None or self.beschaeftigt() or getattr(self.freigabe, "offen", False):
            return
        if mit_taste or (not eigen and (getattr(self, "_wahrscheinlich_nr", None) == nr or self.immer()
                                        or time.monotonic() < getattr(self, "_wach_bis", 0))):
            s.update(nr=nr, auftrag=False)
            self._stoppuhr_zeigen("laeuft", seit_ms=round(max(time.monotonic() - satzende, 0.0) * 1000))

    def kein_satz(self, nr) -> None:
        """Vom Ohr: Aus der Aufnahme nr wird kein Satz (zu kurz, nichts erkannt). Lief die Stoppuhr dafür, hört sie auf."""
        s = getattr(self, "_stoppuhr", None)
        if s is not None and s.get("laeuft") and s.get("nr") == nr and not s.get("auftrag"):
            self._stoppuhr_zeigen("bereit")

    def _stoppuhr_los(self, satzende) -> None:
        """Ein Auftrag aus einem gesprochenen Satz beginnt: Die Stoppuhr läuft (oder schon), ab dem Satzende."""
        s = getattr(self, "_stoppuhr", None)
        if s is None:
            return
        if satzende is None:  # getippt: nicht messen
            if s.get("laeuft"):
                self._stoppuhr_zeigen("bereit")
            return
        s.update(nr=getattr(self, "_satz_nr", None), auftrag=True)
        self._stoppuhr_zeigen("laeuft", seit_ms=round(max(time.monotonic() - satzende, 0.0) * 1000))

    def _stoppuhr_halt(self, wert: float) -> None:
        """Von den Werkzeugen beim Beginn der ersten Aktion, mit bis_aktion_s (Werkzeuge.seit_satzende)."""
        s = getattr(self, "_stoppuhr", None)
        if s is not None and s.get("laeuft"):
            self._stoppuhr_zeigen("halt", wert=wert)

    def _stoppuhr_ergebnis(self, text: str, e) -> None:
        """Nach dem Auftrag: bis_aktion_s aus dem Eintrag tempo in die Liste (bei reinen Antworten hält sie erst jetzt)."""
        s = getattr(self, "_stoppuhr", None)
        wert = (e.zeiten or {}).get("bis_aktion_s") if s is not None else None
        if s is None:
            return
        if wert is None:
            self._stoppuhr_zeigen("bereit")
            return
        s["liste"].append({"text": " ".join(text.split())[:34], "s": wert, "fertig": e.art == "fertig"})
        self._stoppuhr_zeigen("halt", wert=wert)

    def _beenden_satz(self, text: str, mit_taste: bool, eigen: bool) -> bool:
        """Fester Befehl "Dirigent beenden" / "Beende dich" / "Alles beenden". Gilt nur mit Sprechtaste (auch getippt) oder
        mit "Morph" davor (oder kurz nach "Morph" allein; "Alles beenden" nur mit Taste), und nie, wenn er gerade selbst spricht oder es seine eigene
        Stimme sein kann: Sagt Claude dem Nutzer den Befehl vor, darf er sich damit nicht selbst ausschalten."""
        from .weiche import beenden, ohne_weckwort
        wie = beenden(text) or beenden(ohne_weckwort(text, self.k["ohr"]["weckwoerter"]) or "")  # auch mit eigenem Weckwort davor
        if wie is None:
            return False
        if eigen or (self.mund.spricht.is_set() and not mit_taste):
            self.protokoll.schreibe("ignoriert", grund="beenden aus der eigenen Stimme")
            return True
        angesprochen = ohne_weckwort(text, self.k["ohr"]["weckwoerter"]) is not None or time.monotonic() < getattr(self, "_wach_bis", 0)
        if not (mit_taste or angesprochen):
            if self.immer():  # im Modus "immer" ohne "Morph": vielleicht ein Video; nie beenden, aber sagen, wie es geht
                self.protokoll.schreibe("ignoriert", grund="beenden ohne Taste und Weckwort")
                self.blase(T("blase.beenden_wie", weck=self.weckname()))
            return True
        if wie == "alles" and not mit_taste:  # auch die App: nie über das Weckwort (ein Video könnte es sagen)
            self.protokoll.schreibe("ignoriert", grund="alles beenden ohne Taste")
            self.antwort(T("nur_taste.beenden", weck=self.weckname()))
            return True
        self.beenden(wie)
        return True

    def beenden(self, wie: str = "dirigent") -> None:
        """Beendet den Dirigenten sauber: kurze Ansage, dann Auftrag und Karte anhalten, Helfer zu, Claude-Prozesse zu,
        Ohr zu, Bühne zu. Die App bleibt in der Taskleiste und kann ihn neu starten (Rückgabe 10); bei "alles" schliesst sie
        sich auch (11). Kein Neustart nach Absturz, weil die App den Rückgabewert kennt. Eigener Faden mit harter Frist:
        Es geht auch, wenn ein Auftrag hängt."""
        if getattr(self, "_beendet", False):
            return
        self._beendet = True
        code = {"alles": EXIT_ALLES, "neustart": EXIT_NEU}.get(wie, EXIT_SELBST)
        self.protokoll.schreibe("beenden", wie=wie)
        sag(T("kon.beende_alles" if wie == "alles" else "kon.beende"))
        frist = threading.Timer(BEENDEN_FRIST_S, lambda: self._ende_jetzt(code, "Frist"))
        frist.daemon = True
        frist.start()
        threading.Thread(target=self._beenden, args=(code,), daemon=True).start()

    def _beenden(self, code: int) -> None:
        satz = T("beenden" if code in (EXIT_SELBST, EXIT_ALLES) else "eigene.neustart" if code == EXIT_NEU else "eigene.holen")
        self.blase(satz)
        self.mund.sage(satz)
        self.stopp.set()  # ein laufender Auftrag, eine Karte und die Helfer halten an; Claude Code wird dabei beendet
        start = time.monotonic()
        time.sleep(1.0)  # eine Sekunde Ansage
        while self.mund.spricht.is_set() and time.monotonic() - start < 3.0:
            time.sleep(0.05)
        arbeit = getattr(self, "arbeit", None)
        if arbeit is not None and arbeit.is_alive():
            arbeit.join(2.0)
        schritte = [("helfer", lambda: self._leiter and self._leiter.schliessen()), ("chat", self.chat.ende),
                    *[(f"weg_{n}", getattr(h, "ende", None)) for n, h in getattr(self, "wege", {}).items() if hasattr(h, "ende")],
                    ("ohr", lambda: self.ohr and self.ohr.ende()), ("mund", self.mund.still), ("buehne", self.buehne.ende)]
        for name, schritt in schritte:
            try:
                schritt()
            except Exception as e:
                self.protokoll.schreibe("fehler_beenden", schritt=name, grund=repr(e)[:200])
        self._ende_jetzt(code, "sauber")

    def _ende_jetzt(self, code: int, wie: str) -> None:
        self.protokoll.schreibe("beendet", code=code, wie=wie)
        try:
            sys.stdout.flush()
        except Exception:
            pass
        getattr(self, "_exit", __import__("os")._exit)(code)

    def _eigenes_fenster_weg(self) -> None:
        """Liegt das Dirigent-Fenster vorn (der Nutzer hat dort getippt), kommt das Fenster dahinter nach vorn."""
        from . import uia
        from .pfoertner import gesperrt
        vorn = self.w.user32.GetForegroundWindow()
        if vorn not in uia.EIGENE_HWNDS and "morph läuft" not in self.w.titel_von(vorn).lower():
            return
        for f in self.haende.fenster():  # vorderstes zuerst
            if f.hwnd != vorn and not f.klein and "morph läuft" not in f.titel.lower() and not gesperrt(f.prozess, f.titel, self.k.regeln):
                self.w.nach_vorn(f.hwnd)
                return

    _umkreis_uhr = None

    def _frag_gleich(self, sekunden: float = 2.5) -> None:
        """Nur umkreist und nichts gesagt: Dann gilt bald "Was ist das?". Es läuft immer nur eine Uhr, sonst fragte er zweimal."""
        if self._umkreis_uhr is not None:
            self._umkreis_uhr.cancel()
        self._umkreis_uhr = uhr = threading.Timer(sekunden, self._nur_umkreist)
        uhr.daemon = True
        uhr.start()

    def _nur_umkreist(self) -> None:
        from .markierung import STANDARDFRAGE
        if not self.umkreise.hat() or self.beschaeftigt():
            return
        o = self.ohr
        if self.sprechtaste() or o is not None and (o.erkennt_taste.is_set() or o.saetze.unfinished_tasks):  # er sagt doch etwas dazu, es ist nur noch nicht erkannt
            self._frag_gleich(0.5)
            return
        self.satz(T("markierung.frage") or STANDARDFRAGE, True)

    def _hinweis(self, text: str) -> None:
        if self.umkreise.hat():
            return  # wer nur umkreist, muss nichts sagen
        sag(f"  ! {uebersetze(text)}")  # die Hinweise des Ohrs sind deutsch geschrieben
        self.buehne.sende({"art": "sage", "text": T("blase.mikrofon_still")})

    def _sprechzustand(self, spricht: bool) -> None:
        """Die Stimme beginnt oder endet: die Figur sofort nachführen (sonst beim nächsten Blick der Tastenschleife)."""
        if not spricht:
            self.alltag.stimme_fertig()
        self.figur.pruefe()

    def stopptaste(self) -> None:
        self._stopp_um = time.monotonic()
        self.notstopp()

    def notstopp(self) -> None:
        self.alltag.gestoppt()  # vor allem anderen: Sonst begänne das Vorgemerkte, sobald der laufende Auftrag endet, und löschte den Stopp
        self._stopps = getattr(self, "_stopps", 0) + 1  # vor dem Setzen: Ein Auftrag, der gerade anläuft, löscht ihn und sieht dann hier nach (ueberholt)
        self.stopp.set()
        self.mund.still()  # dann still, alles andere danach
        if getattr(self, "strom", None) is not None:
            self.strom.halt()
        self._leise = False
        self.plan = None
        if hasattr(getattr(self, "umkreise", None), "nimm"):
            self.umkreise.nimm()  # sonst fragte er gleich noch "Was ist das?" dazu
        if (erlaubnis := getattr(getattr(self, "werkzeuge", None), "erlaubnis", None)) is not None:
            erlaubnis.ende()  # für immer, auch wenn der nächste Auftrag den Stopp wieder löscht
        self.chat.stopp()  # Warten auf einen Chat und Zuhören für einen Chat enden sofort
        try:
            self.werkzeuge.zeigen_weg()  # Marken, Wellen, Führung: sofort nichts mehr davon
        except Exception:  # ein Fehler hier darf den Rest des Notstopps nie aufhalten
            pass
        if getattr(self, "ordner", None) is not None:
            self.ordner.halt()
        if getattr(self, "aufnahme", None) is not None and (a := self._aufnahme_nehmen()) is not None:  # "Stopp" beim Vormachen: nicht mehr zusehen, nichts lernen
            a.ende(verwerfen=True)
            self._aufnahme_zeigen(0)
        self.mund.still()
        self.figur.halt()
        self.blase(T("blase.gestoppt"))
        self.protokoll.schreibe("notstopp")
        self.alltag.gestoppt()  # auch nichts Vorgemerktes mehr
        self.voraus_weg("Stopp")  # zuletzt: Startet Windows gerade das nächste Claude Code, wartet das einen Moment

    # -- Schleifen -----------------------------------------------------------------------------------------------------
    def tasten(self) -> None:
        """Läuft immer weiter: ein Fehler darf den Notstopp nie abschalten."""
        while True:
            try:
                self._tasten()
            except Exception as e:
                self.protokoll.schreibe("fehler_tasten", grund=repr(e)[:300])
                time.sleep(0.2)

    def _tasten(self) -> None:
        """Stopp-Taste, zweimal Esc, Sprechtaste unterbricht die Stimme, Vollbildspiele."""
        esc_zuletzt, esc_vorher, stopp_vorher, spiel, uhr, sprech_vorher = 0.0, False, False, False, 0.0, False
        getippt = getattr(self.w, "getippt", self.w.gedrueckt)  # auch, wenn die Taste zwischen zwei Blicken schon wieder oben ist
        getippt(self.k["tasten"]["stopp"])  # was vor dem Start gedrückt war, zählt nicht
        while True:
            time.sleep(0.02)
            stopp = getippt(self.k["tasten"]["stopp"])
            esc = self.w.gedrueckt("esc")
            if stopp and not stopp_vorher:
                self.stopptaste()
            if esc and not esc_vorher:
                if time.monotonic() - esc_zuletzt < 0.6 and (self.beschaeftigt() or self.mund.spricht.is_set() or self.ohr is not None and self.ohr.erkennt_taste.is_set()):
                    self.stopptaste()
                esc_zuletzt = time.monotonic()
            stopp_vorher, esc_vorher = stopp, esc
            self.hand.blick()  # bewegt der Nutzer die Maus? Dann wartet die nächste Handlung (Werkzeuge._maus_frei)
            sprech = self.sprechtaste()
            if self.sprechtaste.klemmt and not getattr(self, "_klemmt_gesagt", False):
                self._klemmt_gesagt = True
                self.protokoll.schreibe("ignoriert", grund="Sprechtaste klemmt")
                self.mund.sage(T("taste.klemmt", weck=self.weckname()))
            elif not self.sprechtaste.klemmt:
                self._klemmt_gesagt = False
            self._taste_lange_pruefen(sprech)
            self.figur.pruefe()  # die Figur zeigt, was gerade wirklich ist (Taste, Auftrag, Stimme, Karte)
            self._rand_pruefen()
            self._modus_pruefen()
            self.ohnemodi.aufraeumen()
            self.dauert_pruefen()
            if sprech != sprech_vorher and not self.beschaeftigt() and not self.freigabe.offen:
                if sprech:  # Umkreisen: solange die Taste gehalten ist, gehört die linke Maustaste dem Dirigenten
                    self.umkreise.neu()
                    self.mausweg.an()
                    self.buehne.sende({"art": "umkreisen", "an": True})
                elif self.umkreise.hat():
                    self._frag_gleich()
            if not sprech and sprech_vorher:
                self.mausweg.aus()
                self.buehne.sende({"art": "umkreisen", "an": False})  # immer, damit der Modus nie hängen bleibt
            for fertig in self.mausweg.fertige():
                self.umkreise.dazu([list(p) for p in fertig])
                self.werkzeuge.umkreist_bei(*fertig[-1], fertig=True)
                self.buehne.sende({"art": "nutzer_strich", "punkte": fertig[-600:], "fertig": True})
            if self.mausweg.unten and time.monotonic() - getattr(self, "_strich_zeit", 0) > 0.05:
                self._strich_zeit = time.monotonic()
                self.werkzeuge.umkreist_bei(*(self.mausweg.strich() or [(None, None)])[-1])
                self.buehne.sende({"art": "nutzer_strich", "punkte": self.mausweg.strich()[-600:], "fertig": False})
            if sprech and not sprech_vorher:
                if not self.unterbrach():  # was beim letzten Mal war, zählt nicht mehr; setzt er nur neu an, schon
                    self._unterbrach = None
            elif self._unterbrach is not None:
                self.unterbrach()  # merkt sich, wie lange er schon redet
            if sprech and (self.mund.toent.is_set() or not sprech_vorher and (self.mund.spricht.is_set() or getattr(self.werkzeuge, "erklaert", False))):  # was erst noch käme, wartet von selbst (mund.warte)
                self.verstummen()
            sprech_vorher = sprech
            if time.monotonic() > uhr:
                uhr = time.monotonic() + 2
                self.chat.zeigen()  # hört der Chat nicht mehr zu, geht auch sein Zeichen weg
                self._mikrofon_pruefen()
                jetzt = self.w.vollbild_spiel()
                if jetzt != spiel:
                    spiel = self._spiel = jetzt
                    self.buehne.sende({"art": "schlaf", "an": spiel})
                    if self.ohr:
                        (self.ohr.zuhoeren.clear() if spiel else (self.k["ohr"]["immer_zuhoeren"] or self.immer()) and self.ohr.zuhoeren.set())

    def _taste_lange_pruefen(self, sprech: bool) -> None:
        """Hält der Nutzer die Sprechtaste schon 40 Sekunden, sagt die Blase, dass ab 45 Sekunden nichts mehr angenommen wird."""
        seit = getattr(self.sprechtaste, "seit", None)
        if not sprech or seit is None:
            self._taste_gewarnt = False
            return
        if time.monotonic() - seit > 40 and not getattr(self, "_taste_gewarnt", False):
            self._taste_gewarnt = True
            self.buehne.sende({"art": "sage", "text": T("taste.noch_vier")})

    def _mikrofon_pruefen(self) -> None:
        """Liefert das Mikrofon seit 5 Sekunden nichts mehr (Headset schläft, USB neu verbunden), hört er nichts, auch die
        Sprechtaste nicht. Dann sagt er es und startet die Aufnahme einmal neu, höchstens jede Minute."""
        o = self.ohr
        zuletzt = getattr(o, "letzter_block", None) if o is not None else None
        if zuletzt is None:
            return
        if time.monotonic() - zuletzt < 5:
            if zuletzt - getattr(self, "_mikro_versucht", -1e9) > 6:  # es kommt wirklich wieder Ton: Schon das Öffnen zählt als Lebenszeichen
                self._mikro_gesagt = False
            return
        if time.monotonic() - getattr(self, "_mikro_versucht", -1e9) < 60:
            return
        self._mikro_versucht = time.monotonic()
        if (stand := mikrofon.da()) is not None and not stand[0]:  # gar keines da: Steckt er eines an, meldet es die Wache
            return
        self.protokoll.schreibe("mikrofon_still", sekunden=round(time.monotonic() - zuletzt, 1))
        if not getattr(self, "_mikro_gesagt", False):  # einmal sagen, dann nur noch still neu versuchen (jede Minute)
            self._mikro_gesagt = True
            self.mund.sage(T("mikrofon.neu"))
        threading.Thread(target=o.neu_starten, daemon=True).start()

    def _mikrofone_neu(self, neue: list, weg: list, standard: str) -> None:
        """Ein Mikrofon kam dazu oder ging weg, oder Windows nimmt ein anderes als Standard: Er hört danach über das richtige. Ist eines fest
        eingestellt und da, bleibt er dabei und sagt, wie man wechselt."""
        o = self.ohr
        if o is None:
            return
        self.protokoll.schreibe("mikrofone", neu=neue, weg=weg, standard=standard)
        if neue:
            self._neues_mikro = neue[-1]
        vorher, gescheitert = o.geraet(), 0
        while gescheitert < 3:  # erst, wenn er nicht spricht und der Nutzer nicht mitten im Satz ist, wie lange das auch dauert. Ist das Mikrofon weg, kommt keiner mehr an
            ok = False if self.sprechtaste() or (o.redet() and not o.taub()) else o.neu_starten(True)
            if ok:
                break
            gescheitert += ok is None
            time.sleep(0.5)
        else:  # keines mehr da, oder es geht nicht auf: einmal sagen. Die Wache meldet das nächste
            stand = mikrofon.da()
            self.blase(T("mikrofon.geht_nicht", name=standard or "?") if stand and stand[0] else T("mikrofon.warte"), rot=True)
            return
        jetzt = o.geraet()
        if jetzt != vorher:
            sag(T("kon.mikrofon", name=jetzt))  # sonst stünde im Fenster noch das vom Start
            self.blase(T("mikrofon.jetzt", name=jetzt))
        elif neue and not mikrofon.gleich(neue[-1], jetzt):
            self.blase(T("mikrofon.gefunden", name=neue[-1]))

    def mikrofon_befehl(self, was: str, name: str = "") -> str:
        """ "Welches Mikrofon", "Nimm das neue Mikrofon", "Nimm das Mikrofon Webcam", "Nimm das Standardmikrofon"."""
        o, stand = self.ohr, mikrofon.da()
        alle, standard = stand or ((), "")
        if o is None:
            return T("mikrofon.keines")
        if was == "welches":
            jetzt = o.geraet()
            andere = [n for n in alle if n and not mikrofon.gleich(n, jetzt)]
            self.protokoll.schreibe("mikrofon", name=jetzt, standard=standard, fest=str(self.k["ohr"].get("mikrofon") or ""))
            return (T("mikrofon.welches", name=jetzt) if jetzt != "?" else T("mikrofon.keines")) + (" " + T("mikrofon.standard", name=standard) if standard and jetzt != "?" and not mikrofon.gleich(jetzt, standard) else "") + (" " + T("mikrofon.auch", namen=", ".join(andere)) if andere else "")
        neu = getattr(self, "_neues_mikro", "")  # vielleicht schon wieder abgesteckt
        ziel = "" if was == "standard" else mikrofon.finde(name, alle) if name else neu if neu in alle else next((n for n in alle if n and not mikrofon.gleich(n, o.geraet())), "")
        if was != "standard" and not ziel:
            return T("mikrofon.nicht_gefunden", namen=", ".join(n for n in alle if n) or "?")
        from .ohr import kurzname, merke_mikrofon
        kurz, vorher = kurzname(ziel) if ziel else "", self.k["ohr"]["mikrofon"]
        if sum(kurz.lower() in n.lower() for n in alle) > 1:  # "Realtek" heissen oft zwei: dann der ganze Name
            kurz = ziel
        self.k["ohr"]["mikrofon"] = kurz
        self.mund.still()
        for _ in range(20):
            if (ok := o.neu_starten(True)) is not False:
                break
            time.sleep(0.1)
        if not ok:  # zurück zum alten, sonst wäre er danach taub
            self.k["ohr"]["mikrofon"] = vorher
            o.neu_starten(True)
            return T("mikrofon.geht_nicht", name=ziel or standard or "?")
        try:
            merke_mikrofon(konfigmodul.WURZEL / "einstellungen.toml", kurz)
        except OSError as e:
            self.protokoll.schreibe("fehler_einstellung", art="mikrofon", grund=repr(e)[:200])
        self.protokoll.schreibe("einstellung", art="mikrofon", wert=kurz)
        return T("mikrofon.jetzt", name=o.geraet())

    def _auf_mikrofon_warten(self) -> None:
        """Beim Start ist gar kein Mikrofon da: nicht aufgeben, sondern warten, bis eines angesteckt ist. Ist eines da und geht trotzdem nicht,
        sperrt es Windows (_ohne_mikrofon)."""
        gesagt = False
        while True:
            try:
                return self.ohr.start()
            except Exception as e:  # meist sounddevice.PortAudioError
                stand = mikrofon.da()
                if stand is None or stand[0]:
                    self._ohne_mikrofon(e)
            if not gesagt:
                gesagt = True
                self.figur.laedt = False
                sag(T("mikrofon.warte"))
                self.blase(T("mikrofon.warte"), rot=True)
            while not (mikrofon.da() or ((),))[0]:
                time.sleep(mikrofon.TAKT_S)
            time.sleep(1)  # Windows richtet es noch ein
            mikrofon.neu_einlesen()

    def _ohne_mikrofon(self, fehler: Exception) -> None:
        """Verständlich sagen, was fehlt, aufräumen und mit Code 13 enden: Die App hält das nicht für einen Absturz und startet nicht
        neu."""
        self.protokoll.schreibe("fehler_mikrofon", grund=repr(fehler)[:200])
        self._aufgeben(T("kon.mikrofon_gesperrt", fehler=type(fehler).__name__), T("blase.kein_mikrofon"))

    def _aufgeben(self, grund: str, kurz: str) -> None:
        sag("  ! " + grund)
        self.figur.laedt = False
        self.blase(kurz, rot=True)
        for schritt in [*(getattr(h, "ende", None) for h in getattr(self, "wege", {}).values()), self.buehne.ende]:
            try:
                schritt is not None and schritt()
            except Exception as e:
                self.protokoll.schreibe("fehler_beenden", schritt="aufgeben", grund=repr(e)[:200])
        raise SystemExit(EXIT_GRUND)

    def _versuch(self, teil: str, tut, sonst=None):
        """Beim Start: ein Teil, ohne den er auch läuft. Fällt er aus, steht es im Protokoll, und der Rest geht weiter."""
        try:
            return tut()
        except Exception as e:
            self.protokoll.schreibe("fehler_start", teil=teil, grund=repr(e)[:200], wo=stelle(e))
            return sonst

    def _nach_bereit(self) -> None:
        """Was nach "Bereit" noch zu sagen ist."""
        for teil, tut in (("video", self._video_hinweis), ("alte_stufe", self._alte_stufe_sagen), ("app", self._alte_app_sagen)):
            self._versuch(teil, tut)

    @staticmethod
    def saetze_vorbereiten() -> None:
        """Beim ersten Satz entstehen alle Muster, rund 0.1 s. Das geschieht schon, während die Spracherkennung lädt."""
        try:
            from . import absicht, modelle, nochmal, sofort  # noqa: F401
            from .verhoert import meinte
            from .weiche import verstehe
            for satz in ("Was steht da?", "What does it say there?"):
                verstehe(satz)
                meinte(satz)
                sprachwahl.fuer_satz(satz, "de")
        except Exception:  # nur ein Vorsprung
            pass

    def los(self) -> None:
        from .ohr import Ohr, lade_erkenner, modell_da
        threading.Thread(target=self.saetze_vorbereiten, daemon=True).start()
        self._versuch("bildschirm", self.schirm_melden)
        self.figur.laedt = True
        self.blase(T("blase.lade"))
        threading.Thread(target=self.tasten, daemon=True).start()
        self._versuch("chat", self.chat.dienst_start)  # nur mit [verbinden] an = true
        if self.tippen:
            self.figur.laedt = False
            self.blase(T("blase.bereit"))
            sag(T("kon.bereit_tippen"))
            self._nach_bereit()
            for zeile in sys.stdin:
                if not zeile.strip():
                    break
                self.satz(zeile.strip(), True)
            return
        modell_cpu = self.k["ohr"].get("modell_cpu", "small")
        try:
            erkenner, wie = lade_erkenner(self.k["ohr"]["modell"], lambda s: sag(uebersetze(s)), modell_cpu, konfigmodul.sprache(self.k))
        except Exception as e:
            if modell_da(modell_cpu) or getattr(e, "errno", None) == errno.ENOSPC:
                raise
            self.protokoll.schreibe("fehler_sprachmodell", grund=repr(e)[:200])  # der erste Start ohne Internet: Es liess sich nicht herunterladen
            self._aufgeben(T("kon.kein_sprachmodell", fehler=type(e).__name__), T("blase.kein_sprachmodell"))
        self.ohr = Ohr(erkenner, self.k["ohr"], self.sprechtaste, pegel=lambda v: self.buehne.sende({"art": "pegel", "wert": round(v, 2)}),
                       spricht=self.mund.spricht, hinweis=self._hinweis, toent=self.mund.toent, verworfen=self._verworfen,
                       fehler=lambda e: self.protokoll.schreibe("fehler_ohr", grund=repr(e)[:200]),
                       teilstueck=self.teilstueck, pause=self.pause_im_satz, satzende=self.satz_zu_ende, leer=self.kein_satz)
        self.ohr.auf_cpu = "Prozessor" in wie  # wie: deutsch aus ohr.lade_erkenner
        self.ohr.zu_langsam = self._erkennung_zu_langsam
        self.ohr.karte_voll = self._karte_voll
        self.ohr.laeuft_ab = lambda: self.freigabe.zaehlt
        self.ohr.lohnt_frueh, self.ohr.beginnt = self.voraus_moeglich, self.voraus
        self.ohr.horcht, self.ohr.gerufen = lambda: self.mund.spricht.is_set() or self.beschaeftigt(), self.gerufen
        self.ohr.unverstanden = lambda: self.umkreise.hat() or self.blase(T("blase.nichts_verstanden"))  # wer nur umkreist, muss nichts sagen
        # Mitschreiben nur auf der Grafikkarte (auf dem Prozessor zu langsam); aus mit [ohr] mitschreiben = false
        self.ohr.mitschreiben = "Grafikkarte" in wie and bool(self.k["ohr"].get("mitschreiben", True))
        if "Grafikkarte" in wie and self.k["ohr"].get("zweisprachig", True):  # sagt er einen ganzen Satz in der anderen Sprache, steht er auch so da
            from .hoersprache import Hoersprache
            self.ohr.hoersprache = Hoersprache(self.protokoll.schreibe)
        if self.immer():
            self.ohr.zuhoeren.set()  # Modus "immer": hört auch, wenn immer_zuhoeren (auf "Morph") aus ist
        self._auf_mikrofon_warten()
        self._versuch("mikrofon_wache", lambda: mikrofon.Wache(self._mikrofone_neu).start())
        threading.Thread(target=self.konsole, daemon=True).start()
        immer = (T("kon.immer_modus", weck=self.weckname()) if self.immer() else
                 T("kon.immer_weck", weck=self.weckname()) if self.k["ohr"]["immer_zuhoeren"] else "")
        sag(T("kon.mikrofon", name=self.ohr.geraet()))
        self.protokoll.schreibe("mikrofon", name=self.ohr.geraet(), standard=(mikrofon.da() or ((), ""))[1], fest=str(self.k["ohr"].get("mikrofon") or ""))
        sag(T("kon.bereit", wie=uebersetze(wie), mit=T("kon.mitschreiben") if self.ohr.mitschreiben else "", stimme=self._versuch("stimme", self.mund.welche, "?"),
              taste=tasten_name(self.k["tasten"]["sprechen"]), immer=immer))
        self.figur.laedt = False
        self.blase(T("blase.bereit"))
        self.mund.sage(T("bereit"))
        self._versuch("stimmen", lambda: stimmen.nach_dem_start(self))
        if self.persistent():
            sag(T("persistent.start"))
            self._persistent_zeigen()
        self._nach_bereit()
        while True:
            try:
                text, mit_taste, dauer, *rest = self.ohr.saetze.get(timeout=0.5)  # mit Zeitgrenze, sonst wirkt Strg+C unter Windows nicht
            except queue.Empty:
                continue
            try:
                if mit_taste and len(rest) > 3 and rest[3] in self.ohr.lange:  # lange diktiert: gern, aber wie nach dem Weckwort, falls die Taste klemmte
                    text, mit_taste = f"{self.weckname()}, {text}", False
                self.satz(text, mit_taste, dauer, eigen=bool(rest and rest[0]), satzende=rest[1] if len(rest) > 1 else None,
                          wie=rest[2] if len(rest) > 2 else "", nr=rest[3] if len(rest) > 3 else None)
            except Exception as e:  # ein Fehler in einem Satz darf das Ohr nicht stilllegen
                self.protokoll.schreibe("fehler_satz", grund=repr(e)[:300])
                sag(T("kon.fehler", fehler=repr(e)))
            finally:
                self.ohr.saetze.task_done()  # erst jetzt ist er bei der Karte angekommen (Ohr.redet): vorher läuft kein Countdown ab


# -- Prüfleiter ----------------------------------------------------------------------------------------------------------


def pruefen(k, stufe: str) -> int:
    from . import windows as w
    if sys.platform != "win32":
        sag(T("kon.p.nur_windows"))
        return 2
    w.dpi_an()
    daten = konfigmodul.datenordner()
    if stufe == "system":
        import platform
        import mss
        sag(T("kon.p.system", version=platform.version(), python=platform.python_version(),
              admin=T("kon.p.admin_ja") if w.ist_admin() else T("kon.p.admin_nein")))
        with mss.mss() as s:
            for i, m in enumerate(s.monitors[1:]):
                from .koordinaten import Abbild, bild_tokens
                a = Abbild.von(m["left"], m["top"], m["width"], m["height"], max_tokens=bild_tokens(k["gehirn"].get("bild_tokens", 1600)))
                sag(T("kon.p.schirm", i=i, b=m["width"], h=m["height"], l=m["left"], o=m["top"], bb=a.bild_breite, bh=a.bild_hoehe))
        sag(T("kon.p.fenster", n=len(w.alle_fenster()), titel=repr(w.titel_von(w.user32.GetForegroundWindow()))))
        sag(T("kon.p.taste", taste=k["tasten"]["sprechen"], gedrueckt=w.gedrueckt(k["tasten"]["sprechen"])))
        from .selbsttest import angaben
        for name, wert in angaben(k):
            sag(f"  {name}: {wert}")
        return 0
    if stufe == "bild":
        from .augen import Augen
        from .koordinaten import bild_tokens
        a = Augen(lambda: w.alle_fenster(ohne_titel=True), k.regeln, w.Hand("rctrl", "pause").cursor)
        a.bild_tokens = bild_tokens(k["gehirn"].get("bild_tokens", 1600))
        a.folge_dem_zeiger()
        t = time.monotonic()
        jpeg, abb = a.bild()
        ziel = daten / "probe_bild.jpg"
        ziel.write_bytes(jpeg)
        sag(T("kon.p.bild", b=abb.bild_breite, h=abb.bild_hoehe, kb=len(jpeg) // 1024, s=f"{time.monotonic() - t:.2f}", pfad=ziel))
        sag(T("kon.p.bild_oeffnen"))
        from .selbsttest import Pruefstand, schwarz
        if schwarz(Pruefstand.pixel(jpeg)):
            sag(T("kon.s.f.bild_schwarz", nr=(a.nummer or 0) + 1))
            return 1
        return 0
    if stufe == "buehne":
        from .augen import Augen
        from .buehne import Buehne
        b = Buehne()
        a = Augen(lambda: w.alle_fenster(ohne_titel=True), k.regeln, w.Hand("rctrl", "pause").cursor)
        a.folge_dem_zeiger()
        l, o, br, h = a.schirm()
        b.sende({"art": "schirm", "links": l, "oben": o, "breite": br, "hoehe": h})
        sag(T("kon.p.buehne"))
        time.sleep(4)
        b.sende({"art": "zustand", "zustand": "speaking", "wort": T("kon.p.buehne_wort")})
        b.sende({"art": "zeichne", "formen": [{"form": "kreis", "x": l + br // 2 - 160, "y": o + h // 2 - 60, "x2": l + br // 2 + 160, "y2": o + h // 2 + 60,
                                                "text": T("kon.p.buehne_hier")}, {"form": "pfeil", "x": l + 200, "y": o + 200, "x2": l + br // 2 - 170, "y2": o + h // 2}]})
        time.sleep(4)
        jpeg, _ = a.bild()
        (daten / "probe_buehne.jpg").write_bytes(jpeg)
        sag(T("kon.p.buehne_bild", pfad=daten / "probe_buehne.jpg"))
        time.sleep(3)
        b.sende({"art": "wischen"})
        b.sende({"art": "zustand", "zustand": "idle", "wort": ""})
        time.sleep(1.5)
        b.ende()
        return 0
    if stufe == "selbst":
        from .selbsttest import an_der_konsole
        return an_der_konsole(Dirigent(k, tippen=True))
    if stufe == "speicher":
        from .stresstest import lauf
        return lauf(k, w, sag, daten)
    if stufe == "mikrofon":
        import numpy as np
        import sounddevice as sd
        from .ohr import kurzname, merke_mikrofon
        mme = next((i for i, a in enumerate(sd.query_hostapis()) if a["name"] == "MME"), None)
        geraete = [(i, g["name"]) for i, g in enumerate(sd.query_devices())
                   if g["max_input_channels"] > 0 and g["hostapi"] == mme and "soundmapper" not in g["name"].lower()]
        pegel = {i: [] for i, _ in geraete}
        stroeme = []
        for i, name in geraete:  # alle Mikrofone gleichzeitig messen
            try:
                s = sd.InputStream(device=i, channels=1, samplerate=16000, dtype="float32",
                                   callback=lambda d, *_, i=i: pegel[i].append(float(np.sqrt((d ** 2).mean()))))
                s.start()
                stroeme.append(s)
            except Exception as e:
                sag(T("kon.p.mikro_zu", name=name, fehler=type(e).__name__))
        time.sleep(0.5)
        sag(T("kon.p.mikro_sprechen"))
        for p in pegel.values():
            p.clear()
        time.sleep(5)
        for s in stroeme:
            s.stop()
            s.close()
        werte = sorted(((float(np.percentile(pegel[i], 90)) if pegel[i] else 0.0, name) for i, name in geraete), reverse=True)
        for laut, name in werte:
            sag(f"  {laut:.4f}  {name}")
        laut, name = werte[0] if werte else (0.0, "")
        if laut < 0.006:
            sag(T("kon.p.mikro_still"))
            return 1
        kurz = kurzname(name)
        if merke_mikrofon(konfigmodul.WURZEL / "einstellungen.toml", kurz):
            sag(T("kon.p.mikro_eingetragen", name=name, kurz=kurz))
        else:
            sag(T("kon.p.mikro_eintragen", name=name, kurz=kurz))
        return 0
    if stufe == "erkennung":
        import sounddevice as sd
        from .ohr import Ohr, lade_erkenner, verschriftlichen
        t = time.monotonic()
        m, wie = lade_erkenner(k["ohr"]["modell"], lambda s: sag(uebersetze(s)), k["ohr"].get("modell_cpu", "small"), konfigmodul.sprache(k))
        geraet = None
        if k["ohr"]["mikrofon"]:
            geraet = next((i for i, g in enumerate(sd.query_devices())
                           if g["max_input_channels"] > 0 and k["ohr"]["mikrofon"].lower() in g["name"].lower()), None)
        sag(T("kon.p.geladen", s=f"{time.monotonic() - t:.1f}", wie=uebersetze(wie)))
        probe_satz = ("Morph, open the calculator and compute twelve times twelve." if konfigmodul.sprache(k) == "en" else
                      "Morph, öffne den Rechner und rechne zwölf mal zwölf.")
        input(T("kon.p.enter_sagen", satz=probe_satz))
        sag(T("kon.p.aufnahme"))
        ton = sd.rec(96000, samplerate=16000, channels=1, dtype="float32", device=geraet)
        sd.wait()
        sag(T("kon.p.aufnahme_fertig"))
        t = time.monotonic()
        woerter = Ohr.WOERTER_JE_SPRACHE[konfigmodul.sprache(k)]
        text = verschriftlichen(m, ton[:, 0], konfigmodul.sprache(k), woerter)
        sag(T("kon.p.erkannt", s=f"{time.monotonic() - t:.2f}", text=repr(text)))
        if "Grafikkarte" in wie:  # dasselbe nochmals mit der Frage nach der Sprache: Sie darf kaum etwas kosten
            from .hoersprache import Hoersprache
            h, t = Hoersprache(lambda art, **w: sag(f"  {w}")), time.monotonic()
            text = h.verschriftlichen(m, ton[:, 0], konfigmodul.sprache(k), woerter)
            sag(T("kon.p.erkannt_sprache", s=f"{time.monotonic() - t:.2f}", text=repr(text)))
        if "Prozessor" in wie and k["ohr"].get("modell_cpu", "small") != "large-v3-turbo":  # wie: deutsch aus ohr.lade_erkenner
            from faster_whisper import WhisperModel
            sag(T("kon.p.gross_vergleich"))
            gross = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
            t = time.monotonic()
            text2 = verschriftlichen(gross, ton[:, 0], konfigmodul.sprache(k), woerter)
            gross_s = time.monotonic() - t
            sag(T("kon.p.gross_erkannt", s=f"{gross_s:.2f}", text=repr(text2)))
            from .ohr import CPU_ZU_LANGSAM_S
            if gross_s > CPU_ZU_LANGSAM_S:  # am Laptop 12 bis 20 s je Satz: gar nicht erst anbieten
                sag(T("kon.p.gross_zu_langsam", s=f"{CPU_ZU_LANGSAM_S:.0f}"))
            elif input(T("kon.p.gross_frage")).strip().lower()[:1] in ("j", "y"):
                konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "ohr", "modell_cpu", "large-v3-turbo")
                sag(T("kon.p.eingetragen"))
        return 0
    if stufe == "stimme":
        from .mund import Mund, Zeichenzaehler, piper_holen, piper_passt
        name = k["mund"].get("piper", "de_DE-thorsten-high")
        sprache = konfigmodul.sprache(k)
        modell = None
        try:
            if not name or not piper_passt(name, sprache):  # Piper nur in seiner Sprache (de_DE-... nur auf Deutsch)
                sag(T("kon.p.piper_keine", sprache=sprache, name=name))
            else:
                import piper  # noqa: F401
                modell = piper_holen(name, daten / "piper", lambda s: sag(uebersetze(s)))
        except ImportError:
            sag(T("kon.p.piper_fehlt"))
        except Exception as e:
            sag(T("kon.p.piper_kaputt", fehler=f"{type(e).__name__}: {str(e)[:120]}"))
        m = Mund(k["mund"]["stimme"], schluessel_holen("google"), Zeichenzaehler(daten / "zeichen.json", k["mund"]["zeichen_je_monat"]),
                 piper_modell=modell, sprache=texte_sprache)
        stimmen.anschliessen(m, k)
        proben = {"de": "Guten Abend. So klinge ich jetzt. Zwölf mal zwölf ist hundertvierundvierzig. Der Commit ist auf GitHub, und Claude Code ist im neuen Tab offen.",
                  "en": "Good evening. This is how I sound now. Twelve times twelve is one hundred and forty-four."}
        for sp in sorted(proben, key=lambda sp: sp != sprache):  # zuerst die eingestellte, dann die, in der er einen ganzen Satz der anderen Sprache beantwortet
            with textmodul.in_sprache(sp):
                sag(T("kon.p.stimme", name=m.welche()))
                m.sage(proben[sp])
        time.sleep(1)
        while m.spricht.is_set():
            time.sleep(0.1)
        return 0
    if stufe == "schluessel":
        import anthropic
        s = schluessel_holen("anthropic")
        if not s and k["gehirn"].get("weg", "api") in ("abo", "lokal"):
            sag(T("kon.p.kein_schluessel_noetig", weg=k["gehirn"]["weg"]))
            return 0
        if not s:
            sag(T("kon.p.kein_schluessel"))
            return 1
        modelle = [m.id for m in anthropic.Anthropic(api_key=s).models.list()]  # kostet nichts
        sag(T("kon.p.schluessel_gilt", n=len(modelle), modell=k["gehirn"]["modell"],
              da=T("kon.p.dabei") if k["gehirn"]["modell"] in modelle else T("kon.p.fehlt")))
        sag(T("kon.p.google", wert=T("kon.p.google_da") if schluessel_holen("google") else T("kon.p.google_keiner")))
        return 0
    if stufe == "uia":
        from . import uia
        sag(T("kon.p.uia"))
        time.sleep(5)
        x, y = w.Hand("rctrl", "pause").cursor()
        sag(T("kon.p.unter_zeiger", lage=uia.lage_bei(x, y)))
        sag(T("kon.p.im_fokus", lage=uia.lage_fokus()))
        return 0
    if stufe == "probe":
        import anthropic
        from .augen import Augen
        from .werkzeuge import WERKZEUGE, bildblock
        a = Augen(lambda: w.alle_fenster(ohne_titel=True), k.regeln, w.Hand("rctrl", "pause").cursor)
        a.folge_dem_zeiger()
        jpeg, _ = a.bild()
        kl = anthropic.Anthropic(api_key=schluessel_holen("anthropic"))
        t = time.monotonic()
        r = kl.beta.messages.create(model=k["gehirn"]["modell"], max_tokens=2000, tools=WERKZEUGE, output_config={"effort": "low"},
                                    messages=[{"role": "user", "content": [bildblock(jpeg), {"type": "text", "text":
                                        "Probe für das Programm: Nichts davon wird ausgeführt, die Aufrufe werden nur aufgeschrieben. "
                                        "Rufe in einer einzigen Antwort jedes Werkzeug zur Bildschirmsteuerung genau einmal auf: Bildschirmfoto, "
                                        "Zeigerposition, Maus bewegen, Linksklick mit gehaltener Umschalttaste, Rechtsklick, Mittelklick, Doppelklick, "
                                        "Dreifachklick, Ziehen von links oben zur Mitte, nach unten rollen, Text 'test' tippen, Taste Escape, "
                                        "Umschalttaste 0.1 Sekunden halten, 0.1 Sekunden warten, Zoom auf die linke obere Ecke, Maustaste "
                                        "drücken und wieder loslassen."}]}])
        roh = [b.model_dump(exclude_none=True) for b in r.content]
        (daten / "probe_antwort.json").write_text(json.dumps(roh, indent=1, ensure_ascii=False), encoding="utf-8")
        sag(T("kon.p.probe", s=f"{time.monotonic() - t:.1f}", grund=r.stop_reason, modell=r.model))
        for b in roh:
            if b.get("type") == "tool_use":
                sag(T("kon.p.werkzeug", name=repr(b["name"]), toolset=repr(b.get("toolset_name")),
                      eingabe=json.dumps(b.get("input"), ensure_ascii=False)))
        sag(T("kon.p.ganze_antwort", pfad=daten / "probe_antwort.json"))
        return 0
    if stufe == "rechner":
        d = Dirigent(k, tippen=True)
        d.schirm_melden()
        threading.Thread(target=d.tasten, daemon=True).start()
        threading.Thread(target=d.konsole, daemon=True).start()
        sag(T("kon.p.rechner_karte"))
        t = time.monotonic()
        d.satz(T("kon.p.rechner_satz"), True)
        while d.beschaeftigt():
            time.sleep(0.2)
        sag(T("kon.p.gesamtzeit", s=f"{time.monotonic() - t:.1f}", pfad=konfigmodul.datenordner()))
        time.sleep(4)
        d.buehne.ende()
        return 0
    sag(T("kon.p.unbekannt", stufen=", ".join(stufe_name(s) for s in STUFEN)))
    return 2




def taste_waehlen(k) -> int:
    """Der Nutzer hält die gewünschte Sprechtaste zwei Sekunden; sie wird in einstellungen.toml eingetragen."""
    from . import windows as w
    if sys.platform != "win32":
        sag(T("kon.t.nur_windows"))
        return 2
    erlaubt = [n for n in w.SPRECHTASTEN if n != k["tasten"]["stopp"]]
    sag(T("kon.t.halten"))
    sag(T("kon.t.moeglich", namen=", ".join(tasten_name(n) for n in erlaubt)))
    klemmt = {n for n in erlaubt if w.gedrueckt(n)}  # was schon gedrückt ist, klemmt und zählt nicht
    if klemmt:
        sag(T("kon.t.klemmt", namen=", ".join(tasten_name(n) for n in klemmt)))
    gehalten: dict[str, int] = {}
    ende = time.monotonic() + 20
    while time.monotonic() < ende:
        for n in erlaubt:
            if n not in klemmt and w.gedrueckt(n):
                gehalten[n] = gehalten.get(n, 0) + 1
                if gehalten[n] >= 60:  # rund zwei Sekunden
                    konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "tasten", "sprechen", n)
                    sag(T("kon.t.ist_jetzt", name=tasten_name(n)))
                    return 0
            else:
                gehalten.pop(n, None)
        time.sleep(0.03)
    sag(T("kon.t.keine"))
    return 1


def sprache_vorab() -> str:
    """Die Sprache aus einstellungen.toml, bevor der Befehl läuft (auch für --help, bericht und schluessel, die die Einstellungen
    sonst nicht lesen); nachsichtig: Was fehlt oder kaputt ist, gilt als Deutsch wie bisher. Setzt sie für texte.T."""
    sprache = konfigmodul.sprache(konfigmodul.lies_nachsichtig())
    texte_setzen(sprache)
    return sprache


def parser() -> argparse.ArgumentParser:
    """Die Kommandozeile in der eingestellten Sprache: Name der Sprache zuerst, der andere in Klammern (argparse aliases).
    Jeder Unterbefehl merkt sich seinen deutschen Namen in `befehl`."""
    en = texte_sprache() == "en"
    p = argparse.ArgumentParser(prog="morph", description=T("kon.h.beschreibung"))
    teil = p.add_subparsers(dest="was", required=True, metavar=T("kon.h.befehl"))

    def befehl(name: str, hilfe: str):
        de, englisch = BEFEHLE[name]
        erst, auch = (englisch, de) if en else (de, englisch)
        s = teil.add_parser(erst, aliases=[auch] if auch != erst else [], help=hilfe, description=hilfe)
        s.set_defaults(befehl=name)
        return s

    s = befehl("start", T("kon.h.start"))
    s.add_argument("--tippen", "--type", dest="tippen", action="store_true", help=T("kon.h.tippen"))
    s.add_argument("--debug", action="store_true", help=T("kon.h.debug"))
    stufen = ", ".join(stufe_name(st) for st in STUFEN)
    befehl("pruefen", T("kon.h.pruefen")).add_argument("stufe", nargs="?", default="alle", metavar=T("kon.h.m_stufe"),
                                                      help=T("kon.h.stufe", stufen=stufen))
    befehl("schluessel", T("kon.h.schluessel")).add_argument("name", choices=SCHLUESSEL)
    befehl("einrichten", T("kon.h.einrichten")).add_argument("name", choices=tuple(einrichten.WEGE))
    befehl("bericht", T("kon.h.bericht")).add_argument("anzahl", nargs="?", default="1", metavar=T("kon.h.m_anzahl"),
                                                       help=T("kon.h.anzahl"))
    befehl("taste", T("kon.h.taste"))
    befehl("verbinden", T("kon.h.verbinden")).add_argument("aus", nargs="?", choices=("aus", "off"), help=T("kon.h.verbinden_aus"))
    befehl("bruecke", T("kon.h.bruecke")).add_argument("datei", nargs="?", help=T("kon.h.bruecke_datei"))
    befehl("deinstallieren", T("kon.h.deinstallieren")).add_argument("--ja", "--yes", dest="ja", action="store_true", help=T("kon.h.ja"))
    befehl("app", T("kon.h.app"))
    return p


def nur_ok(text: str) -> bool:
    """Claude hat nichts zu sagen: Man sieht oder hört das Ergebnis ohnehin."""
    return text.strip(" .!").lower() in ("ok", "okay")


def absturzspur(ordner) -> None:
    """Reisst eine Bibliothek das ganze Programm mit (Code 3221225477), steht in absturz.txt, wo jeder Faden gerade war. Nur Dateinamen und
    Zeilen, keine Texte. Der App-Neustart danach bleibt, wie er ist."""
    import faulthandler
    try:
        datei = open(ordner / "absturz.txt", "a", encoding="utf-8")  # bleibt offen, solange er läuft
        datei.write(f"--- Start {time.strftime('%d.%m.%Y %H:%M:%S')}\n")
        datei.flush()
        faulthandler.enable(datei, all_threads=True)
    except (OSError, ValueError, RuntimeError):
        pass  # ohne Spur läuft er genauso


def als_admin() -> bool:
    """Läuft dieses Fenster als Administrator? Dann könnte Claude auch Fenster mit Administratorrechten bedienen: nie."""
    if sys.platform != "win32":
        return False
    from . import windows as w
    return w.ist_admin()


def einrichtung_vor_start(k, frage_erlaubt: bool | None = None, ui=None, holen=None, claude=None) -> int:
    """Vor dem Start: Fehlt der Schlüssel (weg "api") oder Claude Code (weg "abo"), fragt die Konsole kurz, womit er denken
    soll, statt mit einem Fehler zu enden. Ohne Konsole (aus der App) eine Zeile und EXIT_EINRICHTEN: Die App fragt dann
    selbst und startet nicht in einer Schleife neu. 0: weiter starten (k ist dann angepasst)."""
    grund = einrichten.fehlt(k.werte, holen or schluessel_holen, claude)
    if grund is None:
        modell = str(k["gehirn"].get("lokal_modell") or "qwen2.5vl:3b")
        if k["gehirn"].get("weg") == "lokal" and (stand := einrichten.ollama_stand(modell)):
            sag("  ! " + T(f"kon.ein.ollama_{stand}", modell=modell))  # nur ein Hinweis: Ollama startet vielleicht gerade noch
        return 0
    if frage_erlaubt is None:
        frage_erlaubt = einrichten.interaktiv()
    if not frage_erlaubt:
        sag(T("kon.ein.ohne_konsole", grund=einrichten.grund_text(grund)))
        return EXIT_EINRICHTEN
    weg = einrichten.ablauf(ui or einrichten.Konsole(ausgabe=sag), grund, claude=claude,
                            modell=str(k["gehirn"].get("lokal_modell") or "qwen2.5vl:3b"), name=einrichten.schluessel_name(k))
    if weg is None:
        return EXIT_EINRICHTEN
    k.werte["gehirn"]["weg"] = weg
    return 0


def haupt(argv=None) -> int:
    sprache_vorab()
    a = parser().parse_args(argv)
    was = a.befehl
    if was == "bruecke":  # zuerst: von Claude gestartet, auf der Standardausgabe steht nur MCP
        from .bruecke import starte
        return starte(a.datei)
    if was == "bericht":
        import datetime as dt
        from . import bericht
        daten = konfigmodul.datenordner()
        dateien = sorted(daten.glob("protokoll-*.jsonl"))
        if a.anzahl in ("messung", "measure"):  # seit "Stoppuhr an"
            sag(bericht.messung(bericht.zeilen(dateien[-1])) if dateien else T("kon.b.kein_protokoll"))
            return 0
        if not a.anzahl.isdigit():
            sag(T("kon.b.gebrauch"))
            return 2
        teil = bericht.letzter_auftrag(bericht.zeilen(dateien[-1]), int(a.anzahl)) if dateien else []
        sag(bericht.text(teil) if dateien else T("kon.b.kein_protokoll"))
        if (zeit := bericht.tempo(teil)):
            sag(zeit)
        sag(bericht.kosten(daten / "kosten.json", dt.date.today().isoformat()))
        return 0
    if was == "schluessel":
        return schluessel_setzen(a.name)
    if was == "einrichten":
        return einrichten.befehl(a.name, einrichten.Konsole(ausgabe=sag), konfigmodul.lies_nachsichtig(), einrichten.interaktiv(),
                                 holen=schluessel_holen)
    if was == "verbinden":
        from . import anschluss
        if a.aus:
            return anschluss.aus(einrichten.Konsole(ausgabe=sag))
        konto = (konfigmodul.lies_nachsichtig().get("gehirn") or {}).get("konto", "privat")
        return anschluss.einrichten(einrichten.Konsole(ausgabe=sag), einrichten.interaktiv(), konto)
    if was == "deinstallieren":
        if konfigmodul.verbinden_an(konfigmodul.lies_nachsichtig()):
            sag(T("kon.v.entfernen"))
        from .app import powershell, ps_verknuepfung_weg
        weg = None
        if sys.platform == "win32":
            def weg(ordner):
                return powershell(ps_verknuepfung_weg(ordner)).stdout.strip() == "entfernt"
        return einrichten.entfernen(einrichten.Konsole(ausgabe=sag), a.ja, einrichten.interaktiv(), SCHLUESSEL, verknuepfung_weg=weg)
    if was == "app":
        from .app import haupt as app_haupt
        return app_haupt([])
    try:
        k = konfigmodul.lies()
    except (konfigmodul.KonfigFehler, OSError, ValueError) as e:
        sag(T("kon.einstellungen", fehler=e))
        return 2
    if was == "taste":
        return taste_waehlen(k)
    if was == "pruefen":
        stufe = stufe_deutsch(a.stufe)
        if stufe is None:
            sag(T("kon.p.unbekannt", stufen=", ".join(stufe_name(s) for s in STUFEN)))
            return 2
        if stufe in ("rechner", "selbst"):
            code = pruefen(k, stufe)
            sys.stdout.flush()
            __import__("os")._exit(code)  # der Lesefaden hängt an der Tastatur; so endet das Programm ohne Fehlermeldung
        if stufe != "alle":
            return pruefen(k, stufe)
        for st in STUFEN[:STUFEN.index("schluessel") + 1]:
            sag(f"\n=== {stufe_name(st)} ===")
            if pruefen(k, st) != 0:
                sag(T("kon.p.nicht_bestanden", stufe=stufe_name(st)))
                return 1
        weiter = T("kon.p.weiter")
        sag(T("kon.p.durch", weiter=weiter))
        return 0
    if als_admin():  # vor jeder Frage: Als Administrator läuft er nicht, das soll nicht erst nach dem Einrichten auffallen
        sag("  ! " + T("kon.admin"))
        return EXIT_GRUND
    code = einrichtung_vor_start(k)  # erster Start ohne Schlüssel oder ohne Claude Code: fragen statt abbrechen
    if code:
        return code
    from . import windows as w
    if w.laeuft_schon():  # etwa in PowerShell gestartet, und die App läuft auch: Beide hörten und klickten
        sag("  ! " + T("kon.laeuft_schon"))
        return EXIT_GRUND
    w.dpi_an()
    absturzspur(konfigmodul.datenordner())
    try:
        Dirigent(k, a.tippen, a.debug).los()
    except KeyboardInterrupt:
        sag(T("kon.beendet"))
    except OSError as e:
        if e.errno != errno.ENOSPC:
            raise
        sag("  ! " + T("kon.platte_voll"))
        __import__("os")._exit(EXIT_GRUND)
    except SystemExit as e:
        if e.code != EXIT_GRUND:
            raise
        sys.stdout.flush()
        __import__("os")._exit(EXIT_GRUND)  # Fäden, die noch an der Tastatur oder am Ton hängen, halten das Ende nicht auf
    sys.stdout.flush()
    __import__("os")._exit(0)


if __name__ == "__main__":
    sys.exit(haupt())
