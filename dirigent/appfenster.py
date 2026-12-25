"""Das Fenster der App: eine Seite (web/app/app.html) für Startseite, Zuletzt, Einstellungen, Protokoll und den ersten Start. Hier wird übersetzt, zwischen den Nachrichten der
Seite (web/app/app.js: window.nachricht herein, Konsolenzeile "APP:{...}" hinaus) und unserer Leitung (leitung.py). Es gibt dafür keine zweite Stelle.

- lies: Was die Seite schicken darf, steht in DARF und TU, mit Art und Länge jedes Feldes. Alles andere wird verworfen und steht im Protokoll.
- Vermittler: was die Seite zuletzt wissen sollte (Einstellungen, Lage, Zuletzt, Protokoll), damit sie jederzeit neu laden darf, und genau eine Antwort auf jedes "setze". Ohne Qt.
- baue: das Fenster selbst. Qt WebEngine lädt erst hier, also erst, wenn man es braucht oder wenn er bereit ist. Die Seite lädt nichts aus dem Netz und öffnet keine Adresse.

Läuft das Hauptprogramm nicht, zeigt die Seite, was in einstellungen.toml steht, und eine Änderung geht dorthin: Sie gilt, sobald er startet.
"""
from __future__ import annotations

import collections
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

from . import einstellungen, fensterfarbe
from .fensterfarbe import rahmen
from .konfig import ZWEITKONTO
from .texte import T

SEITE = Path(__file__).resolve().parent / "web" / "app" / "app.html"
MELDET = "APP:"  # damit beginnt die Konsolenzeile einer Nachricht (web/app/teile.js)
ZEILEN_MAX, BUENDEL_MS = 5000, 120  # so viele Zeilen hebt er auf; so lange sammelt er neue, bevor die Seite sie bekommt
LADEN_S, RUHE_MIN = 25.0, 10  # so lange darf die Seite brauchen, bis sie sich meldet; so viele Minuten bleibt sie geladen, wenn das Fenster zu ist
SEITEN = ("start", "zuletzt", "einstellungen", "protokoll", "einrichten", "reflexe")
VON_ANFANG = {"ton": "buehne.aussehen", "schrift": "buehne.schrift", "sprache": "sprache", "anrede": "anrede", "name": "name"}  # steht schon in der Adresse der Seite (web/app/anfang.js, app.js), damit ihr erstes Bild stimmt
GROESSE = {"einstellungen": (940, 700), "protokoll": (940, 700), "reflexe": (940, 700), "einrichten": (880, 580), "mindestens": (380, 400)}  # sonst START, mal die Schriftgrösse
START = (520, 580)

# So nennt die Seite, was bei uns anders heisst. Die Stimme hängt an der Sprache (zu_kern)
KENNUNG = {"name": "ohr.name", "nutzer": "nutzer.name", "anrede": "nutzer.anrede", "sprache": "ohr.sprache"}
GLEICH = ("mund.redet", "mund.nicht_hineinreden", "mund.tempo", einstellungen.HOERT, "ohr.frei_handeln", "ohr.mikrofon", "ohr.woerter", "ohr.zweisprachig", "tasten.sprechen", "buehne.aussehen", "buehne.schrift", "buehne.figur", "buehne.skin", "aurora.bewegung", "aurora.look", "aurora.plopp", "buehne.klein", "buehne.stammplatz", "buehne.zeiger", "buehne.videomodus",
          "buehne.video_stumm", "buehne.video_untertitel", "freigabe.karten", "freigabe.countdown_s", "freigabe.countdown_nur_mit_taste", "freigabe.ja_ohne_taste", "freigabe.einstellungen_nur_mit_taste", "pfoertner.zahlwoerter",
          "gehirn.weg", "gehirn.modell", "gehirn.gruendlichkeit", "gehirn.vorausdenken", "gehirn.konto", "kosten.je_auftrag", "kosten.je_tag", "kosten.je_monat", "augen.bildschirm", "dauer.immer", "schwarm.max_helfer", "verbinden.an", "versuche.zuschauen", "versuche.ohne_blinzeln", "versuche.austausch", "versuche.frueh", "versuche.zeigen", "versuche.datei_schreiben",
          "mund.lautstaerke", "buehne.rahmen", "hand.klickpause_s", "lernen.nachlesen", "lernen.papier", "lernen.umstellen", "buehne.tafel_ordnet", "addons.an", "versuche.reflexe", "versuche.von_selbst", "versuche.erklaeren", "versuche.vorschlagen")
STIMME, AUTOSTART = "mund.stimme", "app.autostart"  # AUTOSTART ist keine Einstellung, sondern eine Verknüpfung von Windows
ZEIGT = (*KENNUNG, *GLEICH, STIMME, AUTOSTART)  # mehr stellt man in diesem Fenster nicht um

_TEXT, _WORT = 4000, 200  # so lang darf ein Auftrag sein, und jeder andere Text
DARF = {"bereit": {}, "seite": {"seite": SEITEN, "rubrik": str}, "setze": {"id": ZEIGT, "wert": (str, bool, int, float)}, "schritt": {"von": str, "nach": str}, "fenster": {"was": ("ziehen", "klein", "gross", "zu")}}
TU = {"auftrag": {"text": str}, "anhalten": {}, "mikrofon": {"auf": (*einstellungen.HOERT_WERTE, "aus")}, "nochmal": {"nr": int}, "einschalten": {}, "neustart": {}, "anhoeren": {"stimme": str}, "stimme_laden": {"stimme": str},
      "pegel": {"an": bool}, "taste_waehlen": {"an": bool}, "rufprobe": {"an": bool}, "stopp_uebung": {"an": bool}, "verbinden": {"weg": ("abo", "api", "lokal")}, "pruefen": {}, "bericht": {}, "protokoll_ordner": {}, "datei": {},
      "kopieren": {"nur": ("alles", "fehler")}, "wunsch_weg": {"text": str}, "einrichten": {"tat": str, "wert": str, "feld": str, "gang": int},
      "addon": {"id": str, "tat": ("an", "aus", "ansehen", "stopp", "regler"), "regler": str, "wert": int},
      "reflex": {"tat": ("ausprobieren", "vergessen", "zurueck", "umbenennen", "ueben", "reparieren"), "id": str, "neu": str}}  # addon: ein Klick unter "Add-ons" (addons.Addons.aus_app); einrichten: jeder Klick im ersten Start (kennenlernen.aus_app)
HIER = frozenset({"einschalten", "neustart", "verbinden", "bericht", "protokoll_ordner", "datei", "kopieren"})  # erledigt die App selbst, auch wenn er nicht läuft
NACH_AUSSEN = frozenset({"setze", "tu", "schritt"})  # von einem Programm eingespielt gilt das nicht, solange er arbeitet: Vielleicht klickt er selbst


def _passt(wert, art) -> bool:
    if isinstance(art, tuple) and isinstance(art[0], type):
        return any(_passt(wert, a) for a in art)
    if isinstance(art, tuple):
        return isinstance(wert, str) and wert in art
    if art is str:
        return isinstance(wert, str) and len(wert) <= _WORT
    return isinstance(wert, art) and (art is bool or not isinstance(wert, bool)) and (art is not float or abs(wert) < 1e9) and (art is not int or abs(wert) < 1e9)


def lies(zeile) -> tuple[dict | None, str]:
    """(Nachricht, "") aus einer Konsolenzeile der Seite, (None, was es war), wenn sie das nicht schicken darf, und (None, ""), wenn es keine Nachricht ist."""
    if not isinstance(zeile, str) or not zeile.startswith(MELDET):
        return None, ""
    try:
        d = json.loads(zeile[len(MELDET):])
    except ValueError:
        return None, "?"
    if not isinstance(d, dict) or not isinstance(art := d.get("art"), str):
        return None, "?"
    felder, name = DARF.get(art), art
    if art == "tu":
        was = d.get("was")
        felder, name = TU.get(was) if isinstance(was, str) else None, f"tu {was}"
    if felder is None:
        return None, "".join(z for z in name if z.isprintable())[:40]
    aus = {"art": art} | ({"was": d["was"]} if art == "tu" else {})
    for feld, form in felder.items():
        wert = d.get(feld, "" if feld in ("rubrik", "nach", "von", "neu") else None)
        if feld == "text" and isinstance(wert, str):
            wert = wert[:_TEXT]
        elif not _passt(wert, form):
            return None, f"{name} ({feld})"[:60]
        aus[feld] = wert
    return aus, ""


def zu_kern(id_: str, wert, sprache: str) -> tuple[str, object]:
    """Von der Seite zu uns: (Kennung in einstellungen.py, Wert)."""
    if id_ == STIMME:
        return f"mund.stimme_{sprache}", wert
    if id_ == "gehirn.konto" and wert == "second":
        return id_, ZWEITKONTO
    return KENNUNG.get(id_, id_), wert


_SEITIG = {v: k for k, v in KENNUNG.items()} | {"stimme": STIMME, **{i: i for i in GLEICH}}  # von uns zur Seite: "stimme" ist, womit er in dieser Sprache wirklich spricht


def zur_seite(werte: dict, rufname: str = "") -> dict:
    """Von uns zur Seite: nur, was sie zeigt, in ihrer Schreibweise. rufname: so heisst er, solange er keinen eigenen Namen hat."""
    aus = {}
    for id_, wert in werte.items():
        if (dort := _SEITIG.get(id_)) is None:
            continue
        if dort == "name":
            wert = wert or rufname
        elif dort == "mund.tempo":
            try:
                wert = float(str(wert).replace(",", "."))
            except ValueError:
                wert = 1.0
        elif dort == "gehirn.konto":
            wert = "second" if wert == ZWEITKONTO else "privat"
        aus[dort] = wert
    return aus


def konto_wahl(liste) -> list:
    return [{**x, "wert": "second" if x.get("wert") == ZWEITKONTO else x.get("wert")} for x in liste if isinstance(x, dict)]


def addons_liste(werte: dict) -> list[dict]:
    """Was unter "Add-ons" steht, frisch von der Platte: Ein neuer Ordner ist beim nächsten Öffnen da. Sind sie ausgeschaltet, wird nichts davon geladen."""
    from .konfig import addons_an, datenordner, skin
    if not addons_an(werte):
        return []
    from . import addons
    return addons.fuer_seite(addons.Stand(datenordner() / "addons.json"), wer=skin(werte)["wer"])


def darf_laden(pfad: Path, web: Path) -> bool:
    """Was die Seite von der Platte laden darf: alles unter web/, und von einem Add-on nur sein Bild, nie seinen Code."""
    p, bilder = pfad.resolve(), web.parent / "addons"
    return p.is_relative_to(web) or p.name == "vorschau.png" and p.parent.parent == bilder


class Vermittler:
    """Zwischen der Seite und dem Hauptprogramm. Ruft nur, was hereinkommt:
    kern(art, daten) -> bool: eine Nachricht ans Hauptprogramm, False, wenn es nicht läuft. hier(was, nachricht): was die App selbst tut (HIER, "autostart", "klein", "gross", "zu").
    datei() -> dict: was in einstellungen.toml steht. spaeter(ms, tut): tut es nach dieser Zeit. rufname() -> str. zeile(text, klasse): eine Zeile ins Protokoll."""

    def __init__(self, kern, hier, datei, spaeter, rufname=lambda: "", uhr=time.monotonic):
        self.kern, self.hier, self.datei, self.spaeter, self.rufname, self.uhr = kern, hier, datei, spaeter, rufname, uhr
        self.js = None  # vom Fenster: nimmt eine Nachricht für die Seite (ein Dict)
        self.faerbe = lambda ton: None  # vom Fenster: Jede Ebene bekommt den Grund dieses Tons (fensterfarbe.py)
        self.soll = lambda: None  # vom Fenster: wie gross es für jede Seite würde, {Seite: [Breite, Höhe]}; None: Es bleibt, wie es ist
        self.bereit = False  # hat sich die Seite gemeldet? Vorher ginge jede Nachricht verloren
        self.zeilen: collections.deque = collections.deque(maxlen=ZEILEN_MAX)
        self._neu: list[dict] = []
        self.lage: dict = {"zustand": "laedt"}
        self.arbeitet = False  # läuft ein Auftrag, oder ist eine Karte offen?
        self.werte: dict = {}  # was die Seite über die Einstellungen weiss, in ihrer Schreibweise
        self.dazu: dict = {}  # wahl, gesperrt, neustart, schirme
        self.zuletzt, self.kosten, self.wuensche, self.reflexe = {"eintraege": []}, {}, {"eintraege": []}, {"an": False, "liste": []}
        self.offen: collections.Counter = collections.Counter()  # je Kennung: so viele Antworten schuldet er der Seite noch
        self.autostart: bool | None = None
        self.einrichten: list[dict] = []
        self.richtet_ein, self._nochmals = False, ("", None)
        self.laeuft = ""  # welches Add-on gerade vorgeführt wird
        self.seite, self.rubrik, self._ziel = "start", "", None  # wo sie gerade ist; wo sie hinsoll, sobald sie da ist
        self._verworfen = 0

    # -- zur Seite --------------------------------------------------------------------------------------------------------------------------------------------
    def an_seite(self, art: str, **felder) -> None:
        if (ton := (felder.get("werte") or {}).get("buehne.aussehen")) is not None:
            self.faerbe(fensterfarbe.ton(ton))
        elif art == "abgelehnt" and felder.get("id") == "buehne.aussehen":
            self.faerbe(self.ton)
        if self.bereit and self.js is not None:
            self.js({"art": art, **felder})

    @property
    def sprache(self) -> str:
        return "en" if self.werte.get("sprache") == "en" else "de"

    def gilt(self, id_: str):
        """Was für diese Kennung der Seite gilt; weiss sie es noch nicht, was in der Datei steht."""
        if id_ not in self.werte:
            return zur_seite(einstellungen.jetzt(self.datei()), self.rufname()).get(id_)
        return self.werte[id_]

    @property
    def ton(self) -> str:
        return fensterfarbe.ton(self.gilt("buehne.aussehen"))

    def beginn(self) -> tuple[str, str]:
        """Auf welcher Seite sie beginnt, wenn sie jetzt lädt."""
        return ("einrichten", "") if self.richtet_ein else self._ziel or ("start", "")

    def adresse(self) -> str:
        """Was in der Adresse der Seite steht: Ton, Schriftgrösse, Sprache, Anrede und Name, und wo sie beginnt. Sonst stünde sie zuerst dunkel, deutsch und auf der Startseite da.
        Alles in der Frage, nichts im Anker: Unterschiede sich nur der, lüde der Browser sie nicht neu."""
        alle = zur_seite(einstellungen.jetzt(self.datei()), self.rufname()) | self.werte
        return urlencode({kurz: alle[id_] for kurz, id_ in VON_ANFANG.items() if alle.get(id_)} | {"seite": "/".join(filter(None, self.beginn()))})

    def zeige(self, seite: str, rubrik: str = "") -> None:
        """Dorthin blättern, gleich oder sobald sie geladen ist."""
        self._ziel = None if self.bereit else (seite, rubrik)
        self.an_seite("ansicht", seite=seite, rubrik=rubrik)

    def _alles(self) -> None:
        """Die Seite ist eben geladen: Sie bekommt, was da ist. Was fehlt, kommt gleich nach."""
        self.bereit, self._neu = True, []
        self.offen.clear()
        if not self.kern("stand", {}) or not self.werte:  # bis er antwortet, gilt, was in der Datei steht: Sprache und Aussehen stimmen dann gleich
            self.werte.update(zur_seite(einstellungen.jetzt(self.datei()), self.rufname()))
        self.an_seite("fenster", leiste="system")
        self.an_seite("masse", soll=self.soll())
        self.addons_neu()
        self.an_seite("einstellungen", ganz=True, werte=self.werte, **self.dazu)
        self.an_seite("zuletzt", **self.zuletzt)
        self.an_seite("kosten", **self.kosten)
        self.an_seite("wuensche", **self.wuensche)
        self.an_seite("reflexe", **self.reflexe)
        self.an_seite("protokoll", zeilen=list(self.zeilen))
        self.an_seite("lage", **self.lage)
        if self.richtet_ein:
            for n in self.einrichten:
                self._reiche(n)
        elif self._ziel is not None:
            ziel, self._ziel = self._ziel, None
            if ziel != (self.seite, self.rubrik):  # meist hat sie schon dort begonnen (adresse)
                self.zeige(*ziel)

    def zeile(self, text: str, klasse: str = "normal") -> None:
        """Eine Zeile fürs Protokoll. Neue gehen gebündelt an die Seite: Der Selbsttest schreibt achtzig auf einmal."""
        z = {"zeit": time.strftime("%H:%M:%S"), "text": text.rstrip("\r\n"), "klasse": klasse}
        self.zeilen.append(z)
        if self.bereit:
            self._neu.append(z)
            if len(self._neu) == 1:
                self.spaeter(BUENDEL_MS, self._schicke_zeilen)

    def _schicke_zeilen(self) -> None:
        neu, self._neu = self._neu, []
        if neu:
            self.an_seite("protokoll", neu=True, zeilen=neu)

    def protokoll_text(self, nur_fehler: bool = False, hoechstens: int | None = None) -> str:
        z = [z for z in self.zeilen if not nur_fehler or z["klasse"] == "fehler"]
        return "\n".join(f"{x['zeit']}  {x['text']}" for x in (z[-hoechstens:] if hoechstens else z))

    def _werte_neu(self, werte: dict) -> None:
        """Nur, was sich geändert hat und worauf keine Antwort offen ist: Sonst hielte die Seite es für die Antwort auf ihren letzten Klick."""
        neu = {i: w for i, w in zur_seite(werte, self.rufname()).items() if i not in self.werte or self.werte[i] != w}
        self.werte.update(neu)
        if zeigen := {i: w for i, w in neu.items() if not self.offen[i]}:
            self.an_seite("einstellungen", werte=zeigen)

    def aus_datei(self) -> None:
        """Er läuft nicht: Es gilt, was in der Datei steht."""
        self._werte_neu(einstellungen.jetzt(self.datei()))

    def _antworte(self, id_: str, wert=None, grund: str = "") -> None:
        """Genau eine Antwort je Änderung."""
        if not self.offen[id_]:
            return
        self.offen[id_] -= 1
        if grund:
            self.an_seite("abgelehnt", id=id_, grund=grund)
        else:
            self.werte[id_] = wert
            self.an_seite("einstellungen", werte={id_: wert})
            if id_ in ("addons.an", "buehne.skin"):  # manche gibt es nur für eine Figur
                self.addons_neu()

    def addons_neu(self) -> None:
        try:
            liste = addons_liste(self.datei())
        except Exception as e:  # noqa: BLE001  ein kaputter Ordner hält das Fenster nicht auf
            liste = []
            self.zeile(f"  ! Add-ons: {type(e).__name__}", "fehler")
        self.an_seite("addons", liste=liste, laeuft=self.laeuft)

    def _vorfuehrung(self, daten: dict) -> None:
        """Ein Add-on wird vorgeführt, oder es ist vorbei: Das Fenster macht solange Platz und kommt von selbst wieder (app.py)."""
        war, self.laeuft = self.laeuft, str(daten.get("laeuft") or "")[:40]
        if war != self.laeuft:
            s = daten.get("schirm")
            self.hier("vorfuehrung", {"id": self.laeuft, "schirm": s if isinstance(s, list) and len(s) == 2 else None})

    def _addon(self, n: dict) -> None:
        """Ein Klick unter "Add-ons". Läuft er nicht, steht die Änderung nur in der Datei; "Ansehen" braucht ihn."""
        if self.kern("tu", {k: w for k, w in n.items() if k != "art"}):
            return
        from . import addons
        from .konfig import datenordner
        stand, a = addons.Stand(datenordner() / "addons.json"), next((a for a in addons.alle()[0] if a.id == n["id"]), None)
        if a is None or n["tat"] in ("ansehen", "stopp"):
            self.an_seite("meldung", text=T("kon.app.nein.aus"), rot=True)
        elif n["tat"] in ("an", "aus"):
            stand.schalte(a, n["tat"] == "an")
        elif any(r.id == n["regler"] and 0 <= n["wert"] < len(r.werte) for r in a.regler):
            stand.stelle(a, n["regler"], n["wert"])
        self.addons_neu()

    def autostart_ist(self, an: bool | None, grund: str = "") -> None:
        """Von der App: Startet er mit Windows? Auch als Antwort auf den Schalter. None: Windows sagt es nicht."""
        if an is not None:
            self.autostart = self.werte[AUTOSTART] = an
        if self.offen[AUTOSTART]:
            self._antworte(AUTOSTART, an, grund if grund or an is not None else T("kon.app.nein.autostart"))
        elif an is not None:
            self.an_seite("einstellungen", werte={AUTOSTART: an})

    # -- vom Hauptprogramm --------------------------------------------------------------------------------------------------------------------------------------
    def vom_kern(self, art: str, daten: dict) -> bool:
        """Eine Nachricht der Leitung. True: Dafür soll das Fenster aufgehen."""
        if art == "stand":
            for n in ("schirme", "gesperrt", "neustart", "wahl"):
                if n in daten:
                    self.dazu[n] = self._uebersetze(n, daten[n])
            if dazu := {n: self.dazu[n] for n in ("schirme", "gesperrt", "neustart", "wahl") if n in daten}:
                self.an_seite("einstellungen", **dazu)
            self._werte_neu(daten.get("werte") or {})
        elif art == "gesetzt":
            self._gesetzt(daten)
        elif art == "lage":
            self.lage = {n: str(daten[n]) for n in ("zustand", "mikrofon", "tut", "schritt", "grund") if daten.get(n)}
            self.arbeitet = daten.get("arbeitet") is True or self.lage.get("zustand") in ("denkt", "karte", "spricht")
            self.an_seite("lage", **self.lage)
        elif art == "zuletzt":
            self.zuletzt = {"eintraege": list(daten.get("eintraege") or [])}
            self.an_seite("zuletzt", **self.zuletzt)
        elif art == "wuensche":  # was er noch nicht kann (umstellen.Wuensche)
            self.wuensche = {"eintraege": list(daten.get("eintraege") or [])}
            self.an_seite("wuensche", **self.wuensche)
        elif art == "kosten":
            self.kosten = {n: daten.get(n, 0) for n in ("heute", "monat")}
            self.an_seite("kosten", **self.kosten)
        elif art == "reflexe":
            self.reflexe = {"an": daten.get("an") is True, "liste": [x for x in daten.get("liste") or [] if isinstance(x, dict)]}
            self.an_seite("reflexe", **self.reflexe)
        elif art in ("pegel", "taste", "gerufen", "stimme_spielt", "meldung"):
            self.an_seite(art, **{n: w for n, w in daten.items() if n in ("wert", "id", "gedrueckt", "gehoert", "stimme", "text", "rot")})
        elif art == "addons":
            self._vorfuehrung(daten)
            self.addons_neu()
        elif art == "einrichten":
            return self._erster_start(daten)
        return False

    @staticmethod
    def _uebersetze(was: str, inhalt):
        """wahl, gesperrt und neustart nennen unsere Kennungen, die Seite ihre."""
        if was == "neustart":
            return [_SEITIG[i] for i in inhalt if i in _SEITIG]
        if was in ("wahl", "gesperrt"):
            return {_SEITIG[i]: konto_wahl(w) if i == "gehirn.konto" and was == "wahl" else w for i, w in inhalt.items() if i in _SEITIG}
        return inhalt

    def _gesetzt(self, daten: dict) -> None:
        id_ = str(daten.get("id"))
        dort = STIMME if id_.startswith("mund.stimme_") else _SEITIG.get(id_, id_)
        if daten.get("fehler"):
            if daten.get("nochmals"):  # derselbe Name nochmals heisst: trotzdem
                self._nochmals = (dort, self._zuletzt_gesetzt)
            self._antworte(dort, grund=str(daten["fehler"]))
        else:
            schreibt = "stimme" if dort == STIMME else id_
            self._antworte(dort, zur_seite({schreibt: daten.get("wert")}, self.rufname()).get(dort))

    _zuletzt_gesetzt = None

    def _erster_start(self, daten: dict) -> bool:
        lief, self.richtet_ein = self.richtet_ein, daten.get("laeuft") is True
        self.einrichten = [n for n in daten.get("nachrichten") or [] if isinstance(n, dict)]
        for n in self.einrichten:
            self._reiche(n)
        if lief and not self.richtet_ein and self.seite == "einrichten":  # "Später", mit der Stimme gesagt
            self.zeige("start")
        return self.richtet_ein and not lief

    def _reiche(self, n: dict) -> None:
        """Was der erste Start der Seite zeigen will, ist schon in ihrer Sprache (kennenlernen.fuer_app)."""
        if n.get("art") in ("einrichten", "gehoert", "gerufen", "angehalten", "stimme_spielt", "taste", "lage", "meldung"):
            self.an_seite(n["art"], **{k: w for k, w in n.items() if k != "art"})

    def kern_an(self) -> None:
        self.lage, self.arbeitet = {"zustand": "laedt"}, False
        self.an_seite("lage", **self.lage)
        if self.bereit:
            self.kern("stand", {})

    def kern_weg(self, grund: str = "", zustand: str = "aus", datei: str = "") -> None:
        """Er ist aus, gewollt oder nicht. Was noch offen ist, bekommt jetzt seine Antwort, und die Aufträge von eben sind weg. zustand "fehler": Er läuft, versteht uns aber nicht.
        datei: Er startet nicht, weil sie sich nicht lesen lässt; daneben steht ein Knopf, der sie öffnet."""
        self.lage, self.arbeitet = {"zustand": zustand} | ({"grund": grund} if grund else {}) | ({"datei": datei} if datei else {}), False
        self.zuletzt, self.dazu, self.richtet_ein, self.einrichten = {"eintraege": []}, {}, False, []
        for id_ in [i for i, n in self.offen.items() if n and i != AUTOSTART]:
            while self.offen[id_]:
                self._antworte(id_, grund=T("kon.app.nein.weg"))
        self.werte.pop(STIMME, None)
        self.aus_datei()
        self.an_seite("zuletzt", **self.zuletzt)
        self.an_seite("lage", **self.lage)

    # -- von der Seite --------------------------------------------------------------------------------------------------------------------------------------------
    def von_seite(self, zeile, fremd: bool = False) -> None:
        """Eine Konsolenzeile. fremd: Die letzte Taste oder der letzte Klick in diesem Fenster kam von einem Programm, nicht vom Nutzer."""
        n, verworfen = lies(zeile)
        if verworfen:
            self._verworfen += 1
            if self._verworfen <= 20:
                self.zeile("  ! " + T("kon.app.verworfen", was=verworfen), "fehler")
            self._ohne_antwort(zeile)
        if n is None:
            return
        art = n["art"]
        if fremd and art in NACH_AUSSEN and n.get("was") != "anhalten" and self.arbeitet:
            if art == "setze":
                self.offen[n["id"]] += 1
                self._antworte(n["id"], grund=T("bedien.eingespielt"))
            else:
                self.an_seite("meldung", text=T("bedien.eingespielt"), rot=True)
        elif art == "bereit":
            self._alles()
        elif art == "seite":
            self.seite, self.rubrik = n["seite"], n["rubrik"]
            self.hier("seite", n)
            if n["seite"] == "einstellungen" and not n["rubrik"]:
                self.kern("stand", {})  # Stimmen und Mikrofone kommen und gehen
            if n["seite"] == "einstellungen":
                self.addons_neu()
        elif art == "fenster":
            self.hier(n["was"], n)
        elif art == "setze":
            self._setze(n["id"], n["wert"])
        elif art == "tu" and n["was"] == "addon":
            self._addon(n)
        elif art == "tu" and n["was"] in HIER:
            self.hier(n["was"], n)
        elif not self.kern(art, {k: w for k, w in n.items() if k != "art"}) and not (art == "tu" and n.get("an") is False):
            self.an_seite("meldung", text=T("kon.app.nein.aus"), rot=True)

    def _ohne_antwort(self, zeile) -> None:
        """Auch ein verworfenes "setze" bekommt seine Antwort, sonst zählte die Seite falsch."""
        try:
            d = json.loads(zeile[len(MELDET):])
        except ValueError:
            return
        if isinstance(d, dict) and d.get("art") == "setze" and isinstance(d.get("id"), str):
            self.an_seite("abgelehnt", id=d["id"][:_WORT], grund=T("kon.app.nein.unbekannt" if d["id"] not in ZEIGT else "kon.app.nein.wert"))

    def _setze(self, id_: str, wert) -> None:
        self.offen[id_] += 1
        if id_ == "buehne.aussehen":  # die Seite ist schon umgestellt: Fenster und Rahmen gleich mit
            self.faerbe(fensterfarbe.ton(wert))
        if id_ == AUTOSTART:
            if isinstance(wert, bool):
                self.hier("autostart", {"an": wert})  # antwortet mit autostart_ist
            else:
                self._antworte(id_, grund=T("kon.app.nein.wert"))
            return
        hier, w = zu_kern(id_, wert, self.sprache)
        trotzdem, self._nochmals, self._zuletzt_gesetzt = self._nochmals == (id_, wert), ("", None), wert
        if self.kern("setze", {"id": hier, "wert": w, **({"trotzdem": True} if trotzdem else {})}):
            return
        try:
            einstellungen.nur_datei(self.datei(), hier, w, trotzdem)
        except einstellungen.FalscherWert as e:
            self._nochmals = (id_, wert) if e.nochmals else ("", None)
            self._antworte(id_, grund=str(e))
            return
        jetzt = zur_seite(einstellungen.jetzt(self.datei()) | ({"stimme": w} if id_ == STIMME else {}), self.rufname())
        self._antworte(id_, jetzt.get(id_, wert))


def masse(seite: str, schrift: float, platz: tuple[int, int]) -> tuple[int, int]:
    """Wie gross das Fenster für diese Seite ist: grösser bei grosser Schrift, nie grösser als der Bildschirm (platz: Breite und Höhe, die frei sind)."""
    b, h = GROESSE.get(seite, START)
    return min(round(b * schrift), platz[0] - 40), min(round(h * schrift), platz[1] - 60)


# -- Das Fenster (nur mit PySide6) ----------------------------------------------------------------------------------------------------------------------------------
def baue(vermittler: Vermittler, titel, symbol=None, kaputt=lambda grund: None, zu=lambda: None):
    """titel() -> str: jedes Mal frisch, denn er kann seinen Namen wechseln. kaputt(grund): Die Seite lädt nicht oder stürzt zweimal ab. zu(): Der Nutzer hat es geschlossen."""
    from PySide6.QtCore import QCoreApplication, QEvent, Qt, QTimer, QUrl
    from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPalette
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings, QWebEngineUrlRequestInterceptor
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QVBoxLayout, QWidget
    ordner = SEITE.parent.parent  # web/: app.html benutzt auch ../buehne.css und die Schrift

    class NurHier(QWebEngineUrlRequestInterceptor):
        """Nichts geht ins Netz, was auch immer in der Seite steht."""
        def interceptRequest(self, info):  # noqa: N802 (Qt-Name)
            ziel = info.requestUrl()
            if ziel.scheme() != "data" and not (ziel.isLocalFile() and darf_laden(Path(ziel.toLocalFile()), ordner)):
                info.block(True)

    class Seite(QWebEnginePage):
        def javaScriptConsoleMessage(self, stufe, text, zeile, quelle):  # noqa: N802
            vermittler.von_seite(text, fenster.fremd)
            if vermittler.bereit:
                fenster.uhr.stop()

        def acceptNavigationRequest(self, ziel, art, ganz):  # noqa: N802
            return ziel.isLocalFile() and Path(ziel.toLocalFile()) == SEITE

        def createWindow(self, art):  # noqa: N802
            return None

    class Fenster(QWidget):
        def __init__(self):
            super().__init__()
            self.fremd, self._abgestuerzt, self._fertig = False, -1e9, False
            self.endet = False  # die App geht zu: Jetzt schliesst Qt das Fenster, nicht der Nutzer
            self._eigen: dict[tuple[int, int], tuple[int, int]] = {}  # wie gross er es gezogen hat, je Grösse, die es sonst hätte: Start und Zuletzt teilen sich eine, Einstellungen und Protokoll auch
            self._hwnd = 0
            self._stand_da = False  # war es schon einmal zu sehen? Vorher hat es keinen Ort, den sucht Windows aus
            self._dort, self._soll, self._spaeter = "", (0, 0), False  # _spaeter: Die Seite wechselte, als es den Bildschirm füllte oder angedockt war. Ihre Grösse bekommt es danach
            self.setWindowTitle(titel())
            if symbol is not None:
                self.setWindowIcon(symbol)
            self.rahmen = rahmen()
            self.umschlaege = fensterfarbe.Umschlaege(lambda was, zahlen: vermittler.kern("umschlag", {"was": was, **zahlen}), self._schirm)
            # Ein Profil ohne Namen schreibt nichts auf die Platte: keine Cookies, kein Verlauf
            self.profil = QWebEngineProfile(QCoreApplication.instance())  # es muss die Seite überleben, sonst klagt Qt beim Beenden
            self.waechter = NurHier(self)
            self.profil.setUrlRequestInterceptor(self.waechter)
            self.bild = QWebEngineView(self)
            self.bild.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            self.blatt = Seite(self.profil, self.bild)
            self.faerbe(vermittler.ton)
            self.bild.setPage(self.blatt)
            for name, an in (("LocalContentCanAccessRemoteUrls", False), ("JavascriptCanOpenWindows", False), ("PluginsEnabled", False), ("PdfViewerEnabled", False)):
                if (was := getattr(QWebEngineSettings.WebAttribute, name, None)) is not None:
                    self.blatt.settings().setAttribute(was, an)
            self.blatt.renderProcessTerminated.connect(self._abgestuerzt_)
            lage = QVBoxLayout(self)
            lage.setContentsMargins(0, 0, 0, 0)
            lage.addWidget(self.bild)
            vermittler.js = lambda n: self.blatt.runJavaScript(f"window.nachricht({json.dumps(n)})")
            vermittler.faerbe, vermittler.soll = self.faerbe, self.soll
            self.uhr = QTimer(self, singleShot=True, interval=round(LADEN_S * 1000))
            self.uhr.timeout.connect(lambda: vermittler.bereit or self._geht_nicht(T("kon.app.seite_stumm")))
            self.ruhe = QTimer(self, singleShot=True, interval=RUHE_MIN * 60_000)  # lange zu: Die Seite gibt ihren Speicher frei (rund 150 MB) und lädt beim nächsten Mal neu
            self.ruhe.timeout.connect(self._schlafe)
            self._lade()

        def faerbe(self, ton: str):
            """Alle Ebenen auf einmal (fensterfarbe.py). Die Palette erben nur die Teile dieses Fensters, nie die Dialoge davor; nach ihr richtet auch Qt den Rahmen."""
            self.ton, p = ton, QPalette(self.palette())
            p.setColor(QPalette.ColorRole.Window, QColor(fensterfarbe.GRUND[ton]))
            p.setColor(QPalette.ColorRole.WindowText, QColor(fensterfarbe.TINTE[ton]))
            self.setPalette(p)
            self.blatt.setBackgroundColor(QColor(fensterfarbe.GRUND[ton]))  # auch die Löschfarbe seiner Zeichenfläche
            if self.isVisible():
                self._rahmen()

        def _rahmen(self):
            """Was Windows gehört. Vor dem ersten Zeigen, nach jedem Wechsel des Tons, und wenn Windows selbst hell oder dunkel wird: Dann stellt Qt den Rahmen um."""
            if self.rahmen is not None:
                try:
                    self.rahmen.stelle(int(self.winId()), self.ton)
                except (OSError, AttributeError):
                    pass

        def _schirm(self):
            f = self.screen().availableGeometry()
            return f.x(), f.y()

        def _schlafe(self):
            if not self.isVisible() and vermittler.bereit:
                vermittler.bereit = False
                self.blatt.setLifecycleState(QWebEnginePage.LifecycleState.Discarded)

        def wecke(self):
            """Schlief sie, lädt sie neu; sonst geschieht nichts."""
            if not vermittler.bereit and not self.uhr.isActive():
                self.blatt.setLifecycleState(QWebEnginePage.LifecycleState.Active)
                self._lade()

        def _lade(self):
            vermittler.bereit = False
            self.uhr.start()
            ziel = QUrl.fromLocalFile(str(SEITE))
            ziel.setQuery(vermittler.adresse())
            self.faerbe(vermittler.ton)
            self.bild.load(ziel)
            self.masse(vermittler.beginn()[0])  # auch nach dem Schlaf und nach einem Absturz: Sonst stünde sie zuerst im Fenster der Seite, auf der er es schloss

        def _geht_nicht(self, grund: str):
            if not self._fertig:
                self._fertig, vermittler.bereit, vermittler.js = True, False, None
                self.hide()
                kaputt(grund)

        def _abgestuerzt_(self, wie, code):
            """Einmal lädt sie von selbst neu. Kommt das gleich wieder, geht es hier nicht."""
            vermittler.bereit = False
            if time.monotonic() - self._abgestuerzt < 60:
                self._geht_nicht(T("kon.app.seite_stuerzt", code=code))
                return
            self._abgestuerzt = time.monotonic()
            QTimer.singleShot(300, self._lade)

        def _fest(self) -> bool:
            """Füllt es den Bildschirm, oder hat er es angedockt? Dann bleibt seine Grösse, auf welcher Seite es auch ist."""
            return self.isMaximized() or self.rahmen is not None and (self.isVisible() or self._stand_da) and self.rahmen.angedockt(int(self.winId()))

        def _frei(self) -> tuple[float, tuple[int, int]]:
            frei = self.screen().availableGeometry()
            return float(vermittler.gilt("buehne.schrift") or 1), (frei.width(), frei.height())

        def soll(self) -> dict | None:
            """Für die Seite: Wird es für die nächste grösser oder kleiner, zeigt sie sie erst, wenn es so weit ist."""
            return None if self._fest() else {s: list(self._eigen.get(GROESSE.get(s, START)) or masse(s, *self._frei())) for s in SEITEN}

        def masse(self, seite: str):
            """Startseite klein, Einstellungen breit. Hat er es selbst grösser gezogen, bleibt es dabei."""
            fest, frei, vor = self._fest(), self.screen().availableGeometry(), self._soll
            if self._dort and not fest and not self._spaeter and max(abs(self.width() - vor[0]), abs(self.height() - vor[1])) > 2:  # um ein Pixel rundet Qt auf einem Bildschirm mit anderer Skalierung
                self._eigen[GROESSE.get(self._dort, START)] = (self.width(), self.height())
            self._dort, (schrift, platz) = seite, self._frei()
            self.setMinimumSize(*masse("mindestens", schrift, platz))  # kleiner gezogen läge eins auf dem anderen
            b, h = self._soll = self._eigen.get(GROESSE.get(seite, START)) or masse(seite, schrift, platz)
            self._spaeter = fest and (self._spaeter or self._soll != vor)
            if fest:
                pass
            elif self.isVisible() or self._stand_da and self.greifbar():  # nach unten und rechts wachsen, aber nie über den Rand hinaus. In einem Zug: Sonst ragte es ein Bild lang darüber
                innen = self.geometry()
                self.setGeometry(max(frei.x(), min(self.x(), frei.x() + frei.width() - b - 8)) + innen.x() - self.x(), max(frei.y(), min(self.y(), frei.y() + frei.height() - h - 40)) + innen.y() - self.y(), b, h)
            else:
                self.resize(b, h)
            vermittler.an_seite("masse", soll=self.soll())

        def _nachholen(self):
            """Es füllt den Bildschirm nicht mehr: Jetzt bekommt es die Grösse der Seite, auf der es inzwischen ist. Nie, solange er es hält."""
            if self._spaeter and not self.umschlaege.zieht and not self.isMinimized() and not self._fest():
                self.masse(self._dort)
            else:
                vermittler.an_seite("masse", soll=self.soll())

        def changeEvent(self, ereignis):  # noqa: N802
            super().changeEvent(ereignis)
            if ereignis.type() == QEvent.Type.WindowStateChange:
                QTimer.singleShot(0, self._nachholen)

        def greifbar(self) -> bool:
            """Liegt die Titelleiste auf einem Bildschirm, den es gibt?"""
            x, y, b = self.x(), self.y(), self.width()
            return any(min(x + b, f.x() + f.width()) - max(x, f.x()) >= 80 and f.y() - 10 <= y <= f.y() + f.height() - 30 for f in (s.availableGeometry() for s in QGuiApplication.screens()))

        def _auf_einen_bildschirm(self):
            """Wurde sein Bildschirm abgesteckt, während es zu war, kommt es auf den mit der Maus. Ein offenes schiebt Windows selbst."""
            schirm = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
            if self.isMaximized() or self.greifbar() or schirm is None:
                return
            f = schirm.availableGeometry()
            self.move(f.x() + max(0, (f.width() - self.width()) // 2), f.y() + max(0, (f.height() - self.height()) // 2))

        def zeigen(self, still: bool = False):
            """still: ohne dem Programm davor die Tastatur wegzunehmen."""
            self.ruhe.stop()
            self.wecke()
            if not self.isVisible():
                self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, still)
                self._auf_einen_bildschirm()
            if self.isMinimized():  # showNormal höbe auch auf, dass es gross war
                self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
            if not self.isVisible():  # Rahmen und Grund stimmen, bevor man es sieht
                self._rahmen()
            self.show()
            self._stand_da = True
            self.umschlaege.beginnt_mit(round(self.devicePixelRatioF() * 100))
            if still:
                return
            self.raise_()
            self.activateWindow()
            if sys.platform == "win32":  # ein Klick auf die Figur kam aus einem anderen Prozess: Windows liesse das Fenster sonst dahinter
                from .windows import nach_vorn
                try:
                    nach_vorn(int(self.winId()))
                except OSError:
                    pass

        def nativeEvent(self, art, nachricht):  # noqa: N802
            if sys.platform == "win32":
                try:
                    from . import windows as w
                    from .bedienung import eingespielt
                    n = w.MSG.from_address(int(nachricht))
                    if n.message in (0x0100, 0x0102, 0x0201, 0x0202):  # WM_KEYDOWN, WM_CHAR, linke Maustaste
                        self.fremd = eingespielt(w.user32)
                    elif self._von_windows(n.message, n.wParam, n.lParam, n.hwnd):
                        return True, 1
                except (TypeError, ValueError, AttributeError, OSError):
                    pass
            return False, 0

        def _von_windows(self, nachricht: int, wparam: int, lparam: int, hwnd: int) -> bool:
            """Was mit dem Fenster geschieht. True: erledigt, Qt soll es nicht auch noch tun."""
            if hwnd and hwnd != self._hwnd:  # Qt legte es neu an: Sein Rahmen weiss von nichts, und ein neues Fenster sieht man
                if self._hwnd:
                    self.umschlaege.melde("neu", {})
                self._hwnd = hwnd
                QTimer.singleShot(0, self._rahmen)
            if nachricht == fensterfarbe.WM_LOESCHEN:
                return self.rahmen is not None and self.rahmen.fuelle(hwnd, wparam, self.ton)
            if nachricht in (fensterfarbe.WM_EINSTELLUNG, fensterfarbe.WM_THEMA):
                QTimer.singleShot(0, self._rahmen)
            self.umschlaege.nimm(nachricht, wparam, lparam)
            if nachricht == fensterfarbe.WM_LOSGELASSEN:
                QTimer.singleShot(0, self._nachholen)
            return False

        def closeEvent(self, ereignis):  # noqa: N802
            if self.endet:  # lehnte es jetzt ab, bliebe die App ohne Symbol weiter offen
                ereignis.accept()
                return
            ereignis.ignore()  # nur versteckt: Das nächste Mal ist es sofort da
            self.hide()
            self.ruhe.start()
            zu()
    fenster = Fenster()
    return fenster
