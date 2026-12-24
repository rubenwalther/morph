"""Die Bühne als eigener Prozess: ein durchsichtiges Fenster über dem ganzen Bildschirm, durch das man hindurchklickt.

Sie bekommt JSON-Zeilen auf der Standardeingabe und zeigt an. Stürzt sie ab, läuft Morph ohne Figur weiter.
Das Fenster nimmt nie eine Maus an. Klicks auf seine Knöpfe (Karte, Kreuz, Bedienung an der Figur) fängt bedienung.py, und was ein Klick bewirkt, entscheidet
das Hauptprogramm: {"art": "klick", ...} auf der Standardausgabe. Das Fenster ist von Bildschirmfotos ausgenommen: Claude sieht weder Figur noch Zeichnungen. Im Videomodus (dirigent/videomodus.py) ist es für Aufnahmen sichtbar und nimmt sich vor jedem eigenen Foto
kurz aus; Befehle mit "nr" beantwortet sie mit {"art": "antwort", "nr": ..., "ok": ...} auf der Standardausgabe. Umgekehrt ist sie
für ein Foto MIT Bühne ("foto", Werkzeug ausschnitt) genau so lange sichtbar, wie es dauert.
Es gibt nur dieses eine Fenster: Bei zwei Bildschirmen zieht es dorthin um, wo etwas zu sehen sein soll (Umzug).
Bühne und Figur sind am PC unter Windows gelaufen (Stand 21.12.2026). Der Videomodus (Antwortkanal, Ausblenden fürs Foto) lief
dort noch nie.
"""
from __future__ import annotations

import base64
import collections
import hashlib
import json
import math
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import bedienung

WEB = Path(__file__).parent / "web"
PRAEFIX = "UMKREIS:"
ANTWORT = "ANTWORT:"  # die Seite antwortet auf "fertig" und "foto" (buehne.js melde)
MAX_PUNKTE = 4000
TAKT_ZIEHT_MS, TAKT_MS, TAKT_RUHIG_MS = 16, 40, 120  # so oft sieht sie nach der Maus: solange er etwas zieht, mit der Haut um den Zeiger oder einem Knopf in der Nähe, und sonst
DREID = ("", "schlicht", "aus")  # so zeichnet sie 3D-Modelle: wie gewohnt; genau das, was v8 von der Grafikkarte verlangte (modell.js); ohne Grafikkarte, als Standbild
MESSEN = """(() => {  // "Prüf dich" (selbsttest.py): Bilder je Sekunde, die Grafikkarte, und ob sich das Modell an der Tafel bewegt
  const gl = document.createElement('canvas').getContext('webgl2'), e = gl && gl.getExtension('WEBGL_debug_renderer_info');
  const g = [...document.querySelectorAll('#tafel > *')].findLast(x => x.modell && !x.classList.contains('weg')), wo = () => g ? g.modell.stand().dreh : 0, von = wo(), ab = performance.now();
  const m = window.messung = { laengstes_ms: 0, karte: gl ? String(gl.getParameter(e ? e.UNMASKED_RENDERER_WEBGL : gl.RENDERER)) : '', bilder: 0, ms: 0, modell: !!g, dreht: false,
    ruhig: matchMedia('(prefers-reduced-motion: reduce)').matches };
  if (gl) gl.getExtension('WEBGL_lose_context')?.loseContext();  // sie gehört der Figur und den Modellen
  let vor = ab; const takt = () => { const jetzt = performance.now(); m.bilder++; m.laengstes_ms = Math.max(m.laengstes_ms, Math.round(jetzt - vor)); vor = jetzt; m.ms = jetzt - ab; m.dreht ||= Math.abs(wo() - von) > .02; if (m.ms < DAUER) requestAnimationFrame(takt); };
  requestAnimationFrame(takt);
})()"""


def zu_schirm(punkte, links: int, oben: int, dpr: float) -> list[list[int]]:
    """Seitenpixel der Bühne in echte Bildschirm-Pixel (Bühne liegt bei links/oben, Chromium rechnet in Seitenpixeln)."""
    dpr = dpr if isinstance(dpr, (int, float)) and 0.25 <= dpr <= 8 else 1.0
    return [[links + round(x * dpr), oben + round(y * dpr)] for x, y in punkte]


def _zahl(w) -> bool:
    return isinstance(w, (int, float)) and not isinstance(w, bool) and math.isfinite(w) and abs(w) < 1e6


def lies_umkreis_zeile(zeile: str) -> list[tuple[int, int]] | None:
    """Eine Zeile von der Bühne: die Punkte eines Strichs oder None (kaputt, andere Art, zu gross)."""
    try:
        d = json.loads(zeile)
    except (ValueError, TypeError):
        return None
    punkte = d.get("punkte") if isinstance(d, dict) and d.get("art") == "umkreis" else None
    if not isinstance(punkte, list) or not 1 <= len(punkte) <= MAX_PUNKTE:
        return None
    if not all(isinstance(p, list) and len(p) == 2 and all(map(_zahl, p)) for p in punkte):
        return None
    return [(int(x), int(y)) for x, y in punkte]


def lies_seitenantwort(text: str, links: int, oben: int) -> dict | None:
    """Was die Seite auf "fertig" oder "foto" antwortet: {"nr", "von", "ok", "kasten" in echten Pixeln, "rand"}; None, wenn die Zeile kaputt ist."""
    try:
        d = json.loads(text)
        aus = {"nr": d["nr"], "von": str(d["art"]), "ok": d.get("ok") is True}
    except (ValueError, TypeError, KeyError):
        return None
    if not isinstance(aus["nr"], int) or isinstance(aus["nr"], bool):
        return None
    if d.get("grund"):
        aus["grund"] = str(d["grund"])[:80]
    k = d.get("kasten")
    if isinstance(k, list) and len(k) == 4 and all(map(_zahl, k)):  # schon in Pixeln der Bühne, ab ihrer Ecke
        aus |= {"kasten": [links + round(k[0]), oben + round(k[1]), links + round(k[2]), oben + round(k[3])], "rand": round(d["rand"]) if _zahl(d.get("rand")) else 0}
    return aus


class Sicht:
    """Ist das Fenster der Bühne in Aufnahmen zu sehen? Normal nie. Im Videomodus immer, ausser während eines Fotos für Claude. Für ein Foto MIT
    Bühne genau so lange, wie es dauert, und erst, wenn die Seite dafür bereit ist. "Verbergen" beendet alles andere."""

    def __init__(self):
        self.video = self.verborgen = self.gezeigt = False
        self.nr: int | None = None  # das Foto MIT Bühne, das gerade verlangt ist

    @property
    def wert(self) -> int:
        """Für SetWindowDisplayAffinity: WDA_NONE (0) oder WDA_EXCLUDEFROMCAPTURE (0x11)."""
        return 0 if (self.video or self.gezeigt) and not self.verborgen else 0x11

    def videomodus(self, an: bool) -> None:
        self.foto(None)
        self.video, self.verborgen = an, False

    def verbergen(self, an: bool) -> None:
        self.foto(None)
        self.verborgen = an

    def foto(self, nr: int | None) -> None:
        self.nr, self.gezeigt = nr, False

    def bereit(self, nr: int) -> bool:
        """Die Seite ist so weit. False, wenn das Hauptprogramm nicht mehr darauf wartet: Dann bleibt alles, wie es ist."""
        if nr != self.nr or nr is None:
            return False
        self.gezeigt, self.verborgen = True, False
        return True


def setze_fest(setze, ist, soll: tuple[int, int, int, int], versuche: int = 4) -> bool:
    """Ein Fenster auf (links, oben, breite, hoehe) setzen, bis es wirklich dort liegt. Kommt es auf einen Bildschirm mit anderer Skalierung, schlägt
    Windows eine umgerechnete Grösse vor, und Qt übernimmt sie: Die Bühne ragte dann über den Rand auf den anderen Bildschirm."""
    for _ in range(versuche):
        setze()
        if ist() in (soll, None):  # None: Windows sagt es nicht
            return True
    return False


class Umzug:
    """Die Bühne kommt auf einen anderen Bildschirm, und man sieht dabei nichts doppelt, am falschen Ort oder in der falschen Grösse. Der Reihe nach:
      "umzug"   die Seite blendet alles aus, stellt fertig, was sie gerade zeichnet, und meldet sich
      lege      erst jetzt bewegt sich das Fenster
      "passt"   die Seite meldet sich, sobald sie Grösse und Skalierung des neuen Bildschirms hat
      "schirm"  sie zeigt, was hierher gehört
    Alles andere wartet so lange der Reihe nach. Antwortet die Seite nicht, geht es nach der Frist trotzdem weiter. Bleibt die Bühne, wo sie ist, kommt sie
    nur wieder nach oben. Reine Logik: lege(b), liegt(b), ans_bild(b) und spaeter(s, tue) kommen von haupt."""
    LEEREN_S, PASSEN_S, VERSUCHE = 1.5, 0.9, 3

    def __init__(self, lege, liegt, ans_bild, spaeter):
        self.lege, self.liegt, self.ans_bild, self.spaeter = lege, liegt, ans_bild, spaeter
        self.hier: tuple | None = None
        self._nach: dict | None = None  # wohin sie gerade zieht
        self._schlange: collections.deque = collections.deque()
        self._nr, self._danach, self._versuch = 0, None, 0

    @property
    def zieht(self) -> bool:
        return self._nach is not None

    def dann(self, tue) -> None:
        """Sofort, oder nach dem Umzug in derselben Reihenfolge."""
        if self._nach is not None or self._schlange:
            self._schlange.append(tue)
        else:
            tue()

    def schirm(self, b: dict) -> None:
        self.dann(lambda: self._los(b))

    def antwort(self, nr) -> None:
        """Von der Seite oder von der Uhr: Es zählt das Erste."""
        if self._danach is not None and self._danach[0] == nr:
            danach, self._danach = self._danach[1], None
            danach()

    def _los(self, b: dict) -> None:
        ziel = tuple(int(b[k]) for k in ("links", "oben", "breite", "hoehe"))
        if self.hier in (None, ziel):  # beim Start ist noch nichts zu sehen
            self.hier = ziel
            self.lege(b)
            self.ans_bild(b)
            return
        self.hier, self._nach, self._versuch = ziel, b, 0
        self._frage({"art": "umzug"}, self.LEEREN_S, self._legen)

    def _legen(self) -> None:
        self._versuch += 1
        try:
            self.lege(self._nach)
        finally:  # sonst käme sie aus dem Umzug nie mehr heraus
            self._frage({"art": "passt", "breite": self.hier[2], "hoehe": self.hier[3]}, self.PASSEN_S, self._da)

    def _da(self) -> None:
        if not self.liegt(self._nach) and self._versuch < self.VERSUCHE:  # Windows hat sie inzwischen nochmals verstellt
            return self._legen()
        b, self._nach = self._nach, None
        self._schlange.appendleft(lambda: self.ans_bild(b))
        while self._schlange and self._nach is None:
            try:
                self._schlange.popleft()()
            except Exception as e:  # ein Befehl, der nicht geht, hält die übrigen nicht auf: Was hier liegen bliebe, hielte alles danach für immer an
                print(f"BUEHNE: {type(e).__name__}: {e}", file=sys.stderr, flush=True)

    def _frage(self, b: dict, frist: float, danach) -> None:
        self._nr += 1
        nr, self._danach = self._nr, (self._nr, danach)
        self.spaeter(frist, lambda: self.antwort(nr))  # zuerst die Uhr: Sie geht auch, wenn die Seite nichts mehr annimmt
        self.ans_bild({**b, "nr": nr})


def lies_antwort_zeile(zeile: str) -> dict | None:
    """Eine Antwort der Bühne auf einen Befehl mit Nummer (Videomodus), sonst None."""
    try:
        d = json.loads(zeile)
    except (ValueError, TypeError):
        return None
    if not isinstance(d, dict) or d.get("art") != "antwort" or not isinstance(d.get("nr"), int) or isinstance(d.get("nr"), bool):
        return None
    return d


def seite(dreid: str = "") -> str:
    """dreid: wie 3D-Modelle gezeichnet werden (Buehne.DREID)."""
    def lies(name): return (WEB / name).read_text(encoding="utf-8")
    html = lies("buehne.html")
    for marke, name in (("/*CSS*/", "buehne.css"), ("/*MARKEN_CSS*/", "marken.css"), ("/*FIGUREN_CSS*/", "figuren.css"), ("/*BEDIENUNG_CSS*/", "bedienung.css"), ("/*SAMMELKARTE_CSS*/", "sammelkarte/sammelkarte.css"), ("/*BRUECKE_CSS*/", "sammelkarte/bruecke.css"), ("/*BLOB*/", "dirigent-blob.js"), ("/*MORPH*/", "morph.js"), ("/*TAFEL*/", "tafel.js"), ("/*MODELL*/", "modell.js"),
                         ("/*BUEHNE*/", "buehne.js"), ("/*MARKEN*/", "marken.js"), ("/*FIGUREN*/", "figuren.js"), ("/*SAMMELKARTE*/", "sammelkarte/sammelkarte.js"), ("/*BRUECKE*/", "sammelkarte/bruecke.js"), ("/*ZEIGER*/", "zeiger.js"), ("/*SYMBOLE*/", "app/symbole.js"), ("/*BEDIENUNG*/", "bedienung.js")):
        html = html.replace(marke, lies(name).replace("</script", "<\\/script"))
    for marke, name in (("{{HAND}}", "PatrickHand-latin.woff2"), ("{{HAND_EXT}}", "PatrickHand-latin-ext.woff2"), ("{{INTER}}", "Inter-Morph.woff2")):  # die Seite darf nichts laden
        html = html.replace(marke, "data:font/woff2;base64," + base64.b64encode((WEB / name).read_bytes()).decode())
    return html.replace("{{DREID}}", dreid if dreid in Buehne.DREID else "")


# Was eine neu gestartete Bühne wissen muss, um auszusehen wie vorher; je Art gilt der letzte Befehl. Zeichnungen gehören nicht dazu: Vielleicht starb sie daran
MERKT = {"schirm": "links", "tafel": "ton", "bedienung": "", "platz": "", "zeiger": "an", "zustand": "zustand", "persistent": "an", "modus": "", "aussehen": "", "zettel": "", "chat": "an", "aufnahme": "an",
         "schlaf": "an", "abseits": "an", "lauscht": "", "karte": "aktion"}
PULS = """(() => { const b = document.body, f = document.getElementById('figur'), a = window.ausfall; window.ausfall = { bilder: 0, ms: 0, weg: 0 }; return JSON.stringify({ ausfall: a, leer: b.style.opacity === '0', foto: b.classList.contains('foto') || b.classList.contains('nur'),
  figur: !!f && +getComputedStyle(f).opacity > .02 }); })()"""


def ist_dreid(b: dict) -> bool:
    """Zeichnet dieser Befehl ein 3D-Modell oder bewegt er eines?"""
    return b.get("art") == "raum" or b.get("art") == "zeichne" and any(isinstance(f, dict) and f.get("form") == "modell" for f in b.get("formen") or [])


ENDEN = {0xC0000005: "Zugriff auf fremden Speicher", 0x80000003: "Chromium brach ab", 0xE0000008: "kein Speicher mehr", 0xC0000409: "von Windows abgebrochen", 0xC0000374: "Speicher zerstört",
         0xC00000FD: "Stapel voll"}


def endete(code: int) -> str:
    """Der Rückgabewert fürs Protokoll; was Windows damit meint, steht dabei."""
    code &= 0xFFFFFFFF
    return f"Prozess beendet, Code {code}" + (f" (0x{code:X}{', ' + ENDEN[code] if code in ENDEN else ''})" if code >= 0x80000000 else "")


def krank(stand: dict | None, laedt_s: float) -> str:
    """Was die Bühne über sich sagt ("puls"): leer, wenn sie gesund ist, sonst der Grund fürs Protokoll. laedt_s: So lange läuft sie schon."""
    if stand is None:
        return "Prozess antwortet nicht"
    if not stand.get("geladen"):
        return "Seite lädt nicht" if laedt_s > Buehne.LADEN_S else ""
    for name, text in (("seite_s", "Seite antwortet nicht"), ("zieht_s", "Umzug hängt"), ("leer_s", "bleibt leer")):
        if (s := stand.get(name) or 0) > Buehne.HAENGT_S:
            return f"{text} seit {s:.0f} s"
    return ""


class Buehne:
    """Sendeseite im Hauptprogramm. Sendet nie blockierend; ohne Bühne gehen Befehle still verloren.
    Stirbt oder hängt sie, startet sie neu (hueten), und warum, steht im Protokoll: Sonst wäre die Figur weg, und niemand merkte es (so geschehen unter Windows, 23.12.).
    Geschah es kurz nach einem 3D-Modell, zeichnet die neue einfacher (DREID); das gilt, bis sich am 3D-Teil etwas ändert."""
    DREID = DREID
    NEUSTARTS, IN_S = 4, 900.0  # öfter nicht: Dann liegt es an etwas, das ein Neustart nicht behebt
    PULS_S, HAENGT_S, LADEN_S, NACH_3D_S = 5.0, 20.0, 120.0, 45.0
    AUSFALL_S = 60.0  # höchstens so oft steht im Protokoll, dass Bilder ausfielen

    def __init__(self, an: bool = True, protokoll=None, hueten: bool = True, dreid: str | None = None, merkdatei: Path | None = None):
        self.prozess, self.protokoll, self.hueten, self.merkdatei = None, protokoll, hueten, merkdatei
        self.dreid = dreid if dreid is not None else self._gemerkt()
        self.grund = ""  # warum sie zuletzt wegging
        self.bei_neustart = lambda grund: None  # das Hauptprogramm holt nach, was die neue nicht wissen kann, und sagt es
        self.bei_aus = lambda grund: None  # sie bleibt weg
        self._stand: dict[str, dict] = {}
        self._neustarts: list[float] = []
        self._aus, self._aus_um = [0, 0, 0], -1e9  # ausgefallene Bilder, das längste, verlorene Flächen (_ausgefallen)
        self._schluss = self._weg = False
        self._dreid_um, self._gestartet, self._zuletzt = -1e9, 0.0, ""
        self._wechsel = threading.RLock()  # wer den Prozess tauscht. Geschrieben wird ausserhalb: Hängt sie, bliebe sonst auch hängen, wer sie neu starten will
        self._zuerst: list[dict] = []  # das bekommt eine neue vor allem anderen (_bekannt)
        self._an, self._bereit, self._unwohl, self._hueter = an, False, False, None
        self.bei_umkreis = lambda punkte: None  # das Hauptprogramm setzt hier, was mit den Strichen des Nutzers geschieht
        self.bei_pid = lambda pid: None  # und hier, wer die wirkliche Prozessnummer wissen muss (siehe pid)
        self.bei_klick = lambda k: None  # und hier, was ein Klick auf einen Knopf oder ein getippter Satz bewirkt (bedienung.Bedienung.nimm)
        self._karten, self._karte_offen, self._karten_sperre = 0, 0, threading.Lock()  # jede Karte hat eine Nummer: Ein Klick gilt nur der, auf der er geschah
        self._pid = 0
        self._post: queue.Queue = queue.Queue(maxsize=500)
        self._antworten: dict[int, dict] = {}  # Antworten der Bühne nach Nummer (frage)
        self._antwort_da = threading.Condition()
        self._nr = 0
        if an and self._starte():
            threading.Thread(target=self._schreiber, daemon=True).start()
            self._beginne_zu_hueten()

    def _beginne_zu_hueten(self) -> None:
        if self.hueten:
            self._hueter = threading.Thread(target=self._huete, daemon=True)
            self._hueter.start()

    def fehlt(self) -> bool:
        """Sie sollte da sein und ist es gerade nicht: tot, sie lädt, oder sie rührt sich nicht. Dann sieht der Nutzer auch keine Karte (freigabe.py)."""
        return self._an and not self._schluss and (not self.lebt() or not self._bereit or self._unwohl)

    def _starte(self) -> bool:
        try:
            prozess = subprocess.Popen([sys.executable, "-m", "dirigent.buehne"], stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", env={**os.environ, "DIRIGENT_3D": self.dreid},
                                       creationflags=0x08000000 if sys.platform == "win32" else 0)  # kein Konsolenfenster
        except OSError as e:
            self._melde(e)
            return False
        self.prozess, self._pid, self._gestartet, self._bereit, self._unwohl = prozess, 0, time.monotonic(), False, False
        threading.Thread(target=self._leser, args=(prozess,), daemon=True).start()
        return True

    def _melde(self, e, **mehr) -> None:
        if self.protokoll:
            self.protokoll.schreibe("buehne_weg", grund=str(e), **mehr)

    # -- Sie stirbt oder hängt --------------------------------------------------------------------------------------------------
    def _huete(self) -> None:
        """Fragt alle paar Sekunden, wie es ihr geht. Gestorben meldet der Leser sofort; hier fällt auf, wenn sie nur noch hängt oder leer bleibt."""
        krank_, stumm = 0, 0
        ich = threading.current_thread()
        while not self._schluss and not self._weg and self._hueter in (None, ich):
            time.sleep(self.PULS_S)
            prozess = self.prozess
            if self._schluss or prozess is None or prozess.poll() is not None:
                krank_ = stumm = 0
                continue
            stand = self.frage({"art": "puls"}, self.PULS_S)
            grund = krank(stand, time.monotonic() - self._gestartet)
            self._ausgefallen(stand)
            krank_, stumm = (krank_ + 1 if grund and stand else 0), (stumm + 1 if stand is None else 0)
            self._unwohl = bool(grund) and self.prozess is prozess
            if krank_ >= 2 or stumm * 2 * self.PULS_S > self.HAENGT_S:  # zweimal nacheinander: Nach dem Ruhezustand des PCs stimmen die Zeiten einmal nicht
                krank_ = stumm = 0
                self.neu(grund, prozess)

    def _ausgefallen(self, stand: dict | None) -> None:
        """Fiel auf der Bühne etwas aus (PULS, buehne.js ausfall)? Dann steht es im Protokoll, mit dem freien Speicher der Grafikkarte im selben Augenblick und dem letzten Befehl."""
        a = (stand or {}).get("ausfall")
        if isinstance(a, dict):
            n, ms, weg = (int(a[k]) if _zahl(a.get(k)) else 0 for k in ("bilder", "ms", "weg"))
            self._aus = [self._aus[0] + n, max(self._aus[1], ms), self._aus[2] + weg]
        jetzt = time.monotonic()
        if not (self._aus[0] or self._aus[2]) or not self._aus[2] and jetzt - self._aus_um < self.AUSFALL_S:
            return
        (n, ms, weg), self._aus, self._aus_um = self._aus, [0, 0, 0], jetzt
        if self.protokoll:
            from .speicher import messe
            m = messe()
            self.protokoll.schreibe("buehne_bild", ausgefallen=n, laengstes_ms=ms, grafik_weg=weg, zuletzt=self._zuletzt, vram_frei=m.vram_frei and round(m.vram_frei, 2), vram=m.vram)

    def neu(self, grund: str, prozess=None) -> None:
        """Beendet genau diesen Prozess und startet eine neue Bühne."""
        prozess = prozess or self.prozess
        if prozess is None:
            return
        prozess.absicht = grund  # der Leser merkt ihr Ende vielleicht zuerst und wüsste sonst nur den Code
        pid = self._pid if prozess is self.prozess else 0
        # Unter Windows ist prozess nur ein Starter (siehe pid): zuerst die wirkliche Bühne, solange er noch wartet und ihre Nummer sicher ihr gehört
        for beende in (lambda: pid and pid != prozess.pid and prozess.poll() is None and os.kill(pid, 9 if sys.platform != "win32" else 15), prozess.kill):
            try:
                beende()
            except OSError:
                pass
        self._gestorben(prozess, grund)

    def wieder(self, grund: str) -> bool:
        """Auf seinen Wunsch: eine neue, auch wenn sie nach vielen Abstürzen ausblieb."""
        self._neustarts.clear()
        if self.lebt():
            self.neu(grund)
        else:
            with self._wechsel:
                if self._schluss or self.lebt() or not self._starte():  # eben kam sie von selbst wieder
                    return self.lebt()
                self._weg = False
                self._hole_nach()
                self._beginne_zu_hueten()
        return self.lebt()

    def einfacher(self, dreid: str) -> None:
        """"Prüf dich" fand heraus, wie 3D auf diesem PC geht: ab jetzt so, auch nach dem nächsten Start (auch wieder ganz, wenn das geht)."""
        if dreid in self.DREID and dreid != self.dreid:
            self.dreid = dreid
            self._merke()
            if self.lebt():
                self._dreid_um = -1e9  # gewollt: Sonst gälte ein Modell von eben als Ursache, und sie würde noch einfacher
                self.neu(f"3D ab jetzt {dreid or 'voll'}, laut Selbsttest")

    def _bekannt(self) -> list[dict]:
        return sorted(list(self._stand.values()), key=lambda b: list(MERKT).index(b["art"]))

    def _hole_nach(self) -> None:
        """Die neue erfährt zuerst, wie es war. Was noch in der Post lag, galt der alten: Bleibendes steht in _stand, eine Zeichnung soll sie nicht gleich wieder umbringen."""
        try:
            while True:
                self._post.get_nowait()
        except queue.Empty:
            pass
        self._zuerst = self._bekannt()
        try:
            self._post.put_nowait((self.prozess, {}))  # weckt nur den Schreiber
            if self._schluss:
                self._post.put_nowait(None)
        except queue.Full:  # dann ist er schon wach
            pass

    def _gestorben(self, prozess, grund: str) -> None:
        grund = getattr(prozess, "absicht", "") or grund
        with self._wechsel:
            if self._schluss or prozess is not self.prozess:  # gewollt, oder die neue läuft schon
                return
            jetzt, self.grund = time.monotonic(), grund
            nach = jetzt - self._dreid_um
            self._melde(grund, zuletzt=self._zuletzt, dreid=self.dreid or "voll", nach_3d_s=round(nach) if nach < 3600 else None, lief_s=round(jetzt - self._gestartet))
            if nach < self.NACH_3D_S and self.dreid != self.DREID[-1]:
                self.dreid = self.DREID[self.DREID.index(self.dreid) + 1]
                self._merke()
            self._neustarts = [t for t in self._neustarts if jetzt - t < self.IN_S]
            self.prozess = None
            if not self.hueten:
                pass
            elif len(self._neustarts) >= self.NEUSTARTS or not self._starte():
                self._weg = True
            else:
                self._neustarts.append(jetzt)
                self._dreid_um = -1e9
                self._hole_nach()
        with self._antwort_da:
            self._antwort_da.notify_all()  # wer auf die alte wartet, wartet nicht länger
        if self.hueten:
            try:
                (self.bei_aus if self._weg else self.bei_neustart)(grund)
            except Exception as e:  # noqa: BLE001
                self._melde(e)

    def _kennung(self) -> str:
        return hashlib.sha256((WEB / "modell.js").read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12]

    def _gemerkt(self) -> str:
        """Wie 3D auf diesem PC geht, solange modell.js dieselbe ist: Eine neue Fassung versucht es wieder ganz."""
        try:
            d = json.loads(self.merkdatei.read_text(encoding="utf-8")) if self.merkdatei else {}
            return d["dreid"] if isinstance(d, dict) and d.get("modell") == self._kennung() and d.get("dreid") in self.DREID else ""
        except (OSError, ValueError, KeyError):
            return ""

    def _merke(self) -> None:
        if self.merkdatei:
            try:
                self.merkdatei.write_text(json.dumps({"dreid": self.dreid, "modell": self._kennung()}), encoding="utf-8")
            except OSError:
                pass

    @property
    def pid(self) -> set[int]:
        """Unter Windows ist python.exe einer virtuellen Umgebung nur ein Starter: Das Fenster gehört seinem Kind, und dessen Nummer kennt erst die
        Bühne selbst. Sonst stünde sie als fremdes Fenster in Claudes Liste (Protokoll vom 20.12.: "python.exe: Morph Bühne")."""
        return ({self.prozess.pid} | ({self._pid} if self._pid else set())) if self.prozess else set()

    def lebt(self) -> bool:
        p = self.prozess
        return p is not None and p.poll() is None

    def frage(self, befehl: dict, frist: float) -> dict | None:
        """Sendet den Befehl mit einer Nummer und wartet höchstens frist Sekunden auf die Antwortzeile der Bühne mit derselben
        Nummer. None: keine Bühne oder keine Antwort rechtzeitig."""
        if not self.lebt():
            return None
        with self._antwort_da:
            self._nr += 1
            nr = self._nr
        self.sende({**befehl, "nr": nr})
        ende, prozess = time.monotonic() + frist, self.prozess
        with self._antwort_da:
            while nr not in self._antworten:
                rest = ende - time.monotonic()
                if rest <= 0 or self.prozess is not prozess or prozess is not None and prozess.poll() is not None:  # die gefragte gibt es nicht mehr
                    return None
                self._antwort_da.wait(rest)
            return self._antworten.pop(nr)

    def bei_karte(self, nr, tue) -> bool:
        """tue(), wenn die Karte nr noch dasteht. Beides in einem Zug: Geht sie im selben Augenblick zu, landet das Ja nie bei der nächsten. Die räumt zuerst alte Sätze weg
        (Freigabe._leeren) und bekommt erst danach ihre Nummer."""
        with self._karten_sperre:
            if not nr or nr != self._karte_offen:
                return False
            tue()
            return True

    def _nummeriere(self, karte: dict) -> dict:
        """tut: Diese Karte gehört zu einer blossen Frage (alltag.Alltag._zeig_knopf), nicht zur Freigabe: Was ein Klick darauf bewirkt, steht hier. Escape und die Taste gelten dort nicht, also stehen sie auch nicht auf den Knöpfen."""
        tut, karte = karte.get("tut"), {k: v for k, v in karte.items() if k != "tut"}
        with self._karten_sperre:
            self._karten += 1
            self._karte_offen, self.karte_tut, nr = self._karten, tut, self._karten
        return {**karte, "karte": nr, "knoepfe": bedienung.knoepfe(karte), **(bedienung.kuerzel(karte) if tut is None else {})}

    def sende(self, befehl: dict) -> None:
        art = befehl.get("art")
        if art == "karte":
            befehl = self._nummeriere(befehl)
        elif art == "karte_weg":
            with self._karten_sperre:
                self._karte_offen = 0
        if art in MERKT and (not MERKT[art] or MERKT[art] in befehl):
            self._stand[art] = befehl
        elif art == "karte_weg":
            self._stand.pop("karte", None)
        if ist_dreid(befehl):
            self._dreid_um = time.monotonic()
        if art not in ("puls", "pegel"):
            self._zuletzt = str(art)
        if (prozess := self.prozess):
            try:
                self._post.put_nowait((prozess, befehl))
            except queue.Full:
                pass

    def _leser(self, prozess) -> None:
        """Die Striche des Nutzers von der Bühne; kaputte Zeilen werden übergangen, ein Fehler im Rückruf stoppt das Lesen nicht."""
        if prozess is None or prozess.stdout is None:
            return
        grund = ""
        for zeile in prozess.stdout:
            antwort = lies_antwort_zeile(zeile)
            if antwort is not None and antwort["nr"] == -1:  # die Seite ist abgestürzt; gleich endet auch der Prozess
                grund = str(antwort.get("grund", ""))[:120]
                continue
            if antwort is not None and antwort["nr"] == -2:  # Fehler und Warnungen der Seite
                if self.protokoll:
                    self.protokoll.schreibe("buehne_meldung", meldung=str(antwort.get("meldung", ""))[:180], dreid=self.dreid or "voll")
                continue
            if antwort is not None and antwort["nr"] == 0:  # ihr erstes Lebenszeichen, und nochmals, wenn die Seite steht
                if antwort.get("geladen"):
                    self._bereit = self._bereit or prozess is self.prozess
                    if self.protokoll:
                        self.protokoll.schreibe("buehne_da", nach_s=round(time.monotonic() - self._gestartet, 1), qt=str(antwort.get("qt", ""))[:20], chromium=str(antwort.get("chromium", ""))[:30], dreid=self.dreid or "voll")
                    continue
                self._pid = antwort["pid"] if isinstance(antwort.get("pid"), int) else 0
                self.bei_pid(self._pid)
                continue
            if antwort is not None:
                with self._antwort_da:
                    self._antworten[antwort["nr"]] = antwort
                    for alt in [n for n in self._antworten if n < antwort["nr"] - 50]:  # zu spät gekommene nie ewig aufheben
                        del self._antworten[alt]
                    self._antwort_da.notify_all()
                continue
            punkte, klick = lies_umkreis_zeile(zeile), bedienung.lies_zeile(zeile)
            try:
                if punkte:
                    self.bei_umkreis(punkte)
                elif klick and prozess is self.prozess:
                    self.bei_klick(klick)
            except Exception as e:  # noqa: BLE001
                self._melde(e)
        if self._schluss:
            return
        try:
            code = prozess.wait(5)
        except subprocess.TimeoutExpired:
            code = None
        self._gestorben(prozess, grund or ("Ausgabe zu, Prozess läuft noch" if code is None else endete(code)))

    def _schreibe(self, fuer, b: dict) -> None:
        """fuer: die Bühne, an die der Befehl ging. Eine neue bekommt nie, was der alten galt."""
        with self._wechsel:
            prozess, zuerst, self._zuerst = self.prozess, self._zuerst, []
        if prozess is None:
            return
        try:
            for x in (*zuerst, *([b] if b and fuer is prozess else [])):
                prozess.stdin.write(json.dumps(x, ensure_ascii=False) + "\n")
            prozess.stdin.flush()
        except (OSError, ValueError):  # sie ist eben gestorben: Der Leser merkt es und startet sie neu
            pass

    def _schreiber(self) -> None:
        while (post := self._post.get()) is not None:
            self._schreibe(*post)

    def ende(self) -> None:
        self._schluss = True
        if self.prozess:
            try:
                self._post.put_nowait(None)
            except queue.Full:
                pass
            try:
                self.prozess.stdin.close()
                self.prozess.wait(timeout=2)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                self.prozess.terminate()


def haupt() -> int:
    import signal
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Strg+C beendet das Hauptprogramm, die Bühne folgt still
    from PySide6.QtCore import QObject, Qt, QTimer, Signal
    from PySide6.QtGui import QColor, QCursor
    from PySide6.QtWebEngineCore import QWebEnginePage
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication

    class Post(QObject):
        da = Signal(str)
        ende = Signal()
        klick = Signal(object)  # aus dem Faden des Fangs: (wie, Flaeche)

    app = QApplication(sys.argv[:1])
    bild = QWebEngineView()
    bild.setWindowTitle("Morph Bühne")
    bild.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput
                        | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
    bild.setAttribute(Qt.WA_TranslucentBackground)
    bild.setAttribute(Qt.WA_ShowWithoutActivating)
    bild.setAttribute(Qt.WA_TransparentForMouseEvents)
    stand = {"bereit": False, "maus": None, "ausgenommen": None, "links": 0, "oben": 0, "ort": None, "takt": 0, "ton": "dunkel", "schrift": 1.0, "hinweis": "", "eingabe": None, "repariert": 0, "probe": None, "hwnd": 0}
    sicht = Sicht()
    from .zeiger import Zeigerform
    zeigerform = Zeigerform()
    sys.stdout.reconfigure(encoding="utf-8")
    absturzspur()
    puls = {"seite": None, "zieht": None, "leer": None}  # für "puls": seit wann die Seite eine Antwort schuldet, der Umzug dauert, nichts zu sehen ist
    ausfall = {"bilder": 0, "ms": 0, "weg": 0}  # was die Seite seit dem letzten "puls" davon meldete (buehne.js)
    gemeldet: set[str] = set()

    class Seite(QWebEnginePage):
        """Fängt die Konsolenzeile mit dem Strich des Nutzers ab und gibt sie in echten Pixeln ans Hauptprogramm weiter."""

        def javaScriptConsoleMessage(self, stufe, text, zeile, quelle):  # noqa: N802 (Qt-Name)
            if isinstance(text, str) and text.startswith(ANTWORT):
                von_seite(text[len(ANTWORT):])
                return
            if isinstance(text, str) and text.startswith(bedienung.FLAECHEN):
                fang.setze(*(((), False) if umzug.zieht else bedienung.lies_flaechen(text[len(bedienung.FLAECHEN):], stand["links"], stand["oben"], time.monotonic())))
                fang_blick()
                if (feld := stand["eingabe"]) is not None and feld.offen:  # zieht er die Figur weg oder die Bühne auf den anderen Bildschirm, geht das Feld mit seiner Fläche mit
                    for f in fang.flaechen:
                        if f.tue["was"] == "tippen_ab" and f.tue.get("kasten"):
                            feld.lege(f.tue["kasten"])
                return
            if isinstance(text, str) and text.startswith(bedienung.TAFEL):  # er hat eine Tafel gezogen
                if (gelegt := bedienung.lies_gelegt(text[len(bedienung.TAFEL):], stand["links"], stand["oben"])) and not umzug.zieht:
                    melde("klick", **gelegt)
                return
            if isinstance(text, str) and text.startswith(bedienung.PLATZ):  # er hat die Figur gezogen
                if (wo := bedienung.lies_platz(text[len(bedienung.PLATZ):])) is not None:
                    melde("klick", was="platz", wo=wo)
                return
            if isinstance(text, str) and text.startswith(bedienung.EINTIPPEN):
                for f in bedienung.lies_flaechen(text[len(bedienung.EINTIPPEN):], stand["links"], stand["oben"], time.monotonic())[0][:1]:
                    eintippen(f.tue.get("kasten") or f.kasten)
                return
            if not isinstance(text, str) or not text.startswith(PRAEFIX):
                nr = getattr(stufe, "value", stufe)
                if isinstance(text, str) and isinstance(nr, int) and nr >= 1 and "GPU stall" not in text and len(gemeldet) < 20 and text[:180] not in gemeldet:
                    gemeldet.add(text[:180])  # Warnungen und Fehler, jede einmal: Sonst erführe niemand, dass in der Seite etwas nicht ging
                    antworte(-2, meldung=f"{text[:160]} (Zeile {zeile})")
                return
            try:
                d = json.loads(text[len(PRAEFIX):])
                punkte = [p for p in d["punkte"] if isinstance(p, list) and len(p) == 2 and all(map(_zahl, p))][:MAX_PUNKTE]
                aus = {"art": "umkreis", "punkte": zu_schirm(punkte, stand["links"], stand["oben"], d.get("dpr", 1.0))}
            except (ValueError, KeyError, TypeError):
                return
            if aus["punkte"]:
                sys.stdout.write(json.dumps(aus) + "\n")
                sys.stdout.flush()

    seite_obj = Seite(bild)
    bild.setPage(seite_obj)

    def abgestuerzt(status, code) -> None:
        """Der Teil von Chromium, der die Seite zeichnet, ist weg, und mit ihm Figur und Tafel. Das Hauptprogramm startet eine neue Bühne."""
        antworte(-1, grund=f"Seite abgestürzt: {getattr(status, 'name', status)}, Code {int(code) & 0xFFFFFFFF}")
        ende = threading.Timer(3.0, os._exit, (3,))  # Qt kann beim Aufräumen hängen, wenn die Seite schon weg ist
        ende.daemon = True
        ende.start()
        app.quit()
    if (signal_ := getattr(seite_obj, "renderProcessTerminated", None)) is not None:
        signal_.connect(abgestuerzt)
    seite_obj.setBackgroundColor(QColor(0, 0, 0, 0))
    wartend: list[dict] = []

    def melde(art: str, **felder) -> None:
        sys.stdout.write(json.dumps({"art": art, **felder}) + "\n")
        sys.stdout.flush()

    post = Post()
    if sys.platform == "win32":
        from . import windows
    fang = bedienung.Fang(lambda wie, flaeche: post.klick.emit((wie, flaeche)), windows if sys.platform == "win32" else None,
                          verdeckt=lambda x, y: bedienung.liegt_darueber(windows, stand["hwnd"], x, y))

    def geklickt(was) -> None:
        """Ein Knopf wurde gedrückt oder losgelassen. Die Seite zeigt es, das Hauptprogramm entscheidet; nur das Eingabefeld öffnet die Bühne selbst."""
        wie, flaeche = was
        tue = flaeche.tue if flaeche is not None else {}
        ans_bild({"art": "finger", "wie": wie, "tue": tue})
        if wie != "klick" or not tue["was"]:
            return
        if tue["was"] == "tippen" and tue.get("kasten"):
            eintippen(tue["kasten"])
        elif tue["was"] in ("tippen_ab", "tippen_zu"):
            if stand["eingabe"] is not None:
                stand["eingabe"].ab() if tue["was"] == "tippen_ab" else stand["eingabe"].zu()
        elif tue["was"] not in bedienung.NUR_SEITE:
            melde("klick", **tue)

    def eintippen(kasten: list[int]) -> None:
        def vom_feld(art: str, **felder) -> None:
            if art == "eingabe":
                ans_bild({"art": "eingabe", "an": stand["eingabe"].offen})
            melde(art, **felder)
        if stand["eingabe"] is None:
            stand["eingabe"] = bedienung.baue_eingabe(windows if sys.platform == "win32" else None, vom_feld)
        stand["eingabe"].auf(kasten, stand["ton"], stand["hinweis"], stand["schrift"])
        affinitaet()  # im Videomodus sichtbar, sonst auf keinem Foto, wie die Bühne

    def fang_blick() -> None:
        """Sagt dem Fang, wo die Maus ist. Ist ein Knopf in der Nähe, sieht die Bühne öfter hin."""
        if stand["ort"] is not None:
            fang.blick(stand["ort"], bool(fang.flaechen) and (sys.platform != "win32" or bedienung.zeiger_zu_sehen(windows.user32)))
        takt = TAKT_ZIEHT_MS if fang.haelt() else TAKT_MS if zeigerform.an or fang.flaechen else TAKT_RUHIG_MS
        if takt != stand["takt"]:
            stand["takt"] = takt
            uhr.start(takt)

    def fangprobe(b: dict) -> None:
        """"Prüf dich": mit x und y beginnt die Probe, ohne antwortet sie, was sie sah, und ob die Bühne bis dahin durchklickbar blieb."""
        if sys.platform != "win32":
            antworte(b.get("nr"), ok=False, grund="nur unter Windows")
        elif _zahl(b.get("x")) and _zahl(b.get("y")):
            x, y = int(b["x"]), int(b["y"])
            stand["probe"], verdeckt = bedienung.Fangprobe(windows, x, y), bedienung.liegt_darueber(windows, stand["hwnd"], x, y)  # einen Klick von Hand hielte genau das auf
            QTimer.singleShot(250, lambda: antworte(b.get("nr"), **stand["probe"].stand(), ok=True, verdeckt=verdeckt, repariert=stand["repariert"]))
        elif stand["probe"] is not None:
            antworte(b.get("nr"), **stand["probe"].stand(), ok=True, repariert=stand["repariert"])
            stand["probe"].fang.halt()
            stand["probe"] = None

    def feldprobe(b: dict) -> None:
        """"Prüf dich": mit kasten geht das Eingabefeld dort auf und rückt gleich in seine Fläche auf der Seite, ohne geht es wieder zu. Beide Male: Ist es offen, hat es die
        Tastatur, und wo liegt es wirklich (soll: wo es liegen müsste)?"""
        if sys.platform != "win32":
            antworte(b.get("nr"), ok=False, grund="nur unter Windows")
            return
        if b.get("kasten"):
            eintippen([int(v) for v in b["kasten"]])
        elif stand["eingabe"] is not None:
            stand["eingabe"].zu()
        else:
            antworte(b.get("nr"), ok=False, grund="nie offen")
            return

        def sage() -> None:
            feld = stand["eingabe"]
            l, o, br, h = rechteck(feld) or (0, 0, 0, 0)
            antworte(b.get("nr"), ok=True, offen=feld.offen, vorn=windows.user32.GetForegroundWindow() == int(feld.winId()), kasten=[l, o, l + br, o + h], soll=feld.kasten)
        QTimer.singleShot(250, sage)

    def durchlaessig() -> None:
        """Bei jedem Blick auf die Maus: Nähme die Bühne sie an, ginge am PC kein Klick mehr. Lässt es sich nicht beheben, endet sie; das Hauptprogramm startet eine neue."""
        stand["hwnd"] = int(bild.winId())
        wie = bedienung.halte_durchklickbar(windows.user32, stand["hwnd"])
        if wie == "wieder":
            stand["repariert"] += 1
            if stand["repariert"] <= 3:  # sonst füllte es das Protokoll
                antworte(-2, meldung="Die Bühne nahm die Maus an, jetzt wieder durchklickbar")
        elif wie:
            antworte(-1, grund="Die Bühne liess sich nicht durchklickbar halten")
            bild.hide()
            os._exit(4)

    def ans_bild(b: dict) -> None:
        bild.page().runJavaScript(f"window.befehl({json.dumps(b)})")

    def affinitaet() -> bool:
        """Windows: von Aufnahmen ausgenommen oder nicht (Sicht.wert). Gibt zurück, ob Windows es annahm. Anderswo gibt es keine Ausnahme: False."""
        if sys.platform != "win32":
            return False
        from . import windows as w
        wert = sicht.wert
        ok = bool(w.user32.SetWindowDisplayAffinity(int(bild.winId()), wert))
        stand["ausgenommen"] = ok and wert == 0x11
        if stand["eingabe"] is not None:
            w.user32.SetWindowDisplayAffinity(int(stand["eingabe"].winId()), wert)
        return ok

    def frames_abwarten(n: int = 2) -> bool:
        """Wartet, bis Windows n Bilder fertig zusammengesetzt hat (DwmFlush): Erst dann gilt die neue Affinität für Fotos."""
        import ctypes as C
        dwm = C.WinDLL("dwmapi")
        return all(dwm.DwmFlush() == 0 for _ in range(n))

    def antworte(nr, **felder) -> None:
        if isinstance(nr, int) and not isinstance(nr, bool):
            sys.stdout.write(json.dumps({"art": "antwort", "nr": nr, **felder}) + "\n")
            sys.stdout.flush()

    def rechteck(fenster=bild) -> tuple[int, int, int, int] | None:
        """Wo das Fenster wirklich liegt (links, oben, Breite, Höhe); None, wenn Windows es nicht sagt."""
        from . import windows as w
        try:
            r = w.RECT()
            return (r.left, r.top, r.right - r.left, r.bottom - r.top) if w.user32.GetWindowRect(int(fenster.winId()), w.C.byref(r)) else None
        except (AttributeError, OSError):
            return None

    def liegt(b: dict) -> bool:
        return sys.platform != "win32" or rechteck() in (flaeche(b), None)

    def flaeche(b: dict) -> tuple[int, int, int, int]:
        """Ein Pixel kürzer als der Bildschirm, sonst hält Windows die Bühne für ein Vollbildspiel."""
        return int(b["links"]), int(b["oben"]), int(b["breite"]), int(b["hoehe"]) - 1

    def vorhang(b: dict) -> None:
        """Videomodus (dirigent/videomodus.py): "videomodus" an/aus, "verbergen" vor einem Foto (mit Antwort erst, wenn die
        Bühne wirklich ausgenommen ist), "zeigen" danach. "foto" an/aus: das Gegenstück, ein Foto MIT Bühne."""
        art = b.get("art")
        if art == "videomodus":
            sicht.videomodus(bool(b.get("an")))
            if sys.platform != "win32":  # aus: nichts zu tun; an: geht nur unter Windows
                antworte(b.get("nr"), ok=not sicht.video, **({"grund": "nur unter Windows"} if sicht.video else {}))
                return
            ok = affinitaet() and (sicht.video or frames_abwarten())
            antworte(b.get("nr"), ok=ok, **({} if ok else {"grund": "SetWindowDisplayAffinity"}))
        elif art == "verbergen":
            sicht.verbergen(True)
            if sys.platform != "win32":
                antworte(b.get("nr"), ok=False, grund="nur unter Windows")
                return
            ok = affinitaet() and stand["ausgenommen"] and frames_abwarten()
            antworte(b.get("nr"), ok=bool(ok), **({} if ok else {"grund": "nicht ausgenommen"}))
        elif art == "zeigen":
            sicht.verbergen(False)
            if sys.platform == "win32":
                affinitaet()
        elif art == "foto":  # für ein Foto MIT Bühne: Zuerst macht sich die Seite bereit (von_seite), dann erst wird das Fenster sichtbar
            an, windows = bool(b.get("an")), sys.platform == "win32"
            if an and not (windows and stand["bereit"]):
                antworte(b.get("nr"), ok=False, grund="lädt noch" if windows else "nur unter Windows")
                return
            sicht.foto(b.get("nr") if an else None)
            if an:
                ans_bild(b)
                return
            ok = not windows or affinitaet() and (sicht.video or frames_abwarten())  # wieder ausgenommen, bevor das nächste gewöhnliche Foto kommt
            if stand["bereit"]:
                ans_bild(b)
            antworte(b.get("nr"), ok=bool(ok))

    def von_seite(text: str) -> None:
        """Die Seite ist fertig mit Zeichnen, oder sie steht bereit für das Foto MIT Bühne: erst jetzt wird das Fenster dafür sichtbar."""
        d = lies_seitenantwort(text, stand["links"], stand["oben"])
        if d is None:
            return
        if d["von"] in ("umzug", "passt"):
            umzug.antwort(d["nr"])
            return
        ok = d["ok"]
        if ok and d["von"] == "foto":
            if not sicht.bereit(d["nr"]):  # zu spät: Das Hauptprogramm hat aufgegeben, und sichtbar darf sie dann nicht mehr werden
                return
            ok = affinitaet() and frames_abwarten()
        antworte(d["nr"], **{k: v for k, v in d.items() if k in ("kasten", "rand", "grund")}, ok=bool(ok))

    def lege(b: dict) -> None:
        """Legt das Fenster in echten Pixeln auf einen Monitor, zuoberst."""
        stand["links"], stand["oben"] = int(b["links"]), int(b["oben"])
        if sys.platform == "win32":
            from . import windows as w
            hwnd, soll = int(bild.winId()), flaeche(b)
            if not setze_fest(lambda: w.user32.SetWindowPos(hwnd, w.H(-1), *soll, 0x0050), rechteck, soll):
                print("BUEHNE: Windows legt das Fenster nicht genau auf den Bildschirm", file=sys.stderr, flush=True)
            if not affinitaet():
                print("BUEHNE: Das Fenster lässt sich nicht von Bildschirmfotos ausnehmen", file=sys.stderr, flush=True)
            if (feld := stand["eingabe"]) is not None and feld.offen:  # sonst läge die Bühne über dem, was er gerade schreibt
                feld.raise_()
        else:
            bild.setGeometry(b["links"], b["oben"], b["breite"], b["hoehe"])

    umzug = Umzug(lege, liegt, ans_bild, lambda s, tue: QTimer.singleShot(round(s * 1000), tue))

    def annehmen(zeile: str) -> None:
        try:
            b = json.loads(zeile)
        except ValueError:
            return
        if not isinstance(b, dict):
            return
        if b.get("art") in ("videomodus", "verbergen", "zeigen", "foto"):  # sofort, auch bevor die Seite geladen ist; an die Seite geht nur "foto"
            if b["art"] == "foto":  # zieht sie gerade um, wäre noch nichts zu sehen
                umzug.dann(lambda: vorhang(b))
            else:
                vorhang(b)
            return
        if b.get("art") == "tafel":
            stand["ton"] = str(b.get("ton"))
        if b.get("art") == "bedienung" and _zahl(b.get("schrift")):
            stand["schrift"] = min(max(float(b["schrift"]), 1.0), 1.3)
        if b.get("art") == "lauscht":
            stand["hinweis"] = str((b.get("worte") or {}).get("platzhalter") or "")
        if b.get("art") == "zeiger" and "an" in b:  # nur mit der Haut um den Mauszeiger fragt sie öfter nach der Maus und nach ihrer Form
            zeigerform.an = bool(b["an"])
            fang_blick()
        if b.get("art") == "messen":
            umzug.dann(lambda: messe(b))
            return
        if b.get("art") in ("fangprobe", "feldprobe"):
            (fangprobe if b["art"] == "fangprobe" else feldprobe)(b)
            return
        if b.get("art") == "puls":
            jetzt = time.monotonic()
            antworte(b.get("nr"), ok=True, geladen=stand["bereit"], ausfall=dict(ausfall), **{f"{k}_s": round(jetzt - t, 1) if t is not None else 0 for k, t in puls.items()})
            ausfall.update(bilder=0, ms=0, weg=0)
            return
        if stand["bereit"]:
            zeige(b)
        else:
            if b.get("art") == "schirm":  # das Fenster liegt schon richtig, wenn die Seite geladen ist
                lege(b)
            wartend.append(b)

    def zeige(b: dict) -> None:
        if b.get("art") == "schirm":
            umzug.schirm(b)
        else:
            umzug.dann(lambda: ans_bild(b))

    def messe(b: dict) -> None:
        """"messen" für "Prüf dich": ms lang zählen, dann antworten. Mit ms 0 heisst die Antwort nur: Die Seite steht."""
        if not stand["bereit"]:
            antworte(b.get("nr"), ok=False, grund="lädt noch")
            return
        dauer = min(max(int(b.get("ms") or 0), 0), 10_000)
        seite_ = bild.page()
        seite_.runJavaScript(MESSEN.replace("DAUER", str(dauer)))

        def da(text) -> None:
            gut = isinstance(text, str) and text.startswith("{")
            antworte(b.get("nr"), ok=gut, **({"messung": json.loads(text)} if gut else {"grund": "die Seite sagt nichts"}))

        def hole() -> None:
            frage = "JSON.stringify(window.messung || null)"
            try:
                seite_.runJavaScript(frage, 0, da)
            except TypeError:  # ältere Fassungen von PySide6 kennen die Welt (0) an dieser Stelle nicht
                seite_.runJavaScript(frage, da)
        QTimer.singleShot(dauer + 120, hole)

    def geladen(ok: bool) -> None:
        stand["bereit"] = ok
        if ok:
            antworte(0, geladen=True, **fassungen())
        for b in wartend:
            zeige(b)
        wartend.clear()

    def maus() -> None:
        if sys.platform == "win32":
            from . import windows as w
            p = w.POINT()
            w.user32.GetCursorPos(w.C.byref(p))
            ort = (p.x, p.y)
        else:
            ort = (QCursor.pos().x(), QCursor.pos().y())
        if sys.platform == "win32":
            durchlaessig()
        stand["ort"] = ort
        fang_blick()
        form = zeigerform.lies()  # leer, solange [buehne] zeiger aus ist
        if stand["bereit"] and not umzug.zieht and (ort, form) != stand["maus"]:
            stand["maus"] = (ort, form)
            ans_bild({"art": "maus", "x": ort[0], "y": ort[1], **form})

    post.da.connect(annehmen)
    post.klick.connect(geklickt)
    post.ende.connect(app.quit)  # Hauptprogramm weg: Fenster auch weg

    def leser() -> None:
        for zeile in sys.stdin:
            post.da.emit(zeile)
        post.ende.emit()

    sys.stdin.reconfigure(encoding="utf-8")
    uhr = QTimer()
    uhr.timeout.connect(maus)
    fang_blick()

    def sieh_nach() -> None:
        """Alle drei Sekunden: Rührt sich die Seite noch, und ist sie nicht aus Versehen leer geblieben (Umzug, Foto)?"""
        jetzt = time.monotonic()
        puls["zieht"] = (puls["zieht"] or jetzt) if umzug.zieht else None

        def da(text) -> None:
            try:
                d = json.loads(text)
            except (ValueError, TypeError):
                return
            puls["seite"] = None
            if isinstance(a := d.get("ausfall"), dict) and all(_zahl(a.get(k)) for k in ausfall):
                ausfall.update(bilder=ausfall["bilder"] + int(a["bilder"]), ms=max(ausfall["ms"], int(a["ms"])), weg=ausfall["weg"] + int(a["weg"]))
            leer = d.get("leer") or d.get("foto") or not d.get("figur")
            puls["leer"] = (puls["leer"] or time.monotonic()) if leer and not umzug.zieht else None
        if not stand["bereit"]:
            return
        puls["seite"] = puls["seite"] or jetzt  # es zählt nur eine offene Frage: Kommt diese Uhr unter Last nicht dran, sieht das nicht nach Hängen aus
        try:
            bild.page().runJavaScript(PULS, 0, da)
        except TypeError:  # wie bei "messen"
            bild.page().runJavaScript(PULS, da)
    wache = QTimer()
    wache.timeout.connect(sieh_nach)
    wache.start(3000)
    bild.loadFinished.connect(geladen)
    bild.setHtml(seite(os.environ.get("DIRIGENT_3D", "")))
    bild.show()
    threading.Thread(target=leser, daemon=True).start()
    return app.exec()


def fassungen() -> dict:
    """Welches Qt und welches Chromium darin: Ein Fehler kann mit einer neuen Fassung kommen oder gehen."""
    try:
        import PySide6
        from PySide6.QtWebEngineCore import qWebEngineChromiumVersion
        return {"qt": str(PySide6.__version__), "chromium": str(qWebEngineChromiumVersion())}
    except (ImportError, AttributeError):
        return {}


def absturzspur(name: str = "absturz_buehne.txt") -> None:
    """Reisst eine Bibliothek sie mit, steht in dieser Datei, wo jeder Faden gerade war (absturz.py). Auch für die App."""
    from .absturz import spur
    from .konfig import datenordner
    try:
        spur(datenordner() / name)
    except OSError:
        pass


def melde_nummer() -> None:
    """Als Erstes, noch bevor Qt lädt: die eigene Prozessnummer (siehe Buehne.pid)."""
    print(json.dumps({"art": "antwort", "nr": 0, "pid": os.getpid()}), flush=True)


if __name__ == "__main__":
    melde_nummer()
    sys.exit(haupt())
