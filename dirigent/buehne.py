"""Die Bühne als eigener Prozess: ein durchsichtiges Fenster über dem ganzen Bildschirm, durch das man hindurchklickt.

Sie bekommt JSON-Zeilen auf der Standardeingabe und zeigt an. Stürzt sie ab, läuft der Dirigent ohne Figur weiter.
Einzige Ausnahme vom reinen Anzeigen: Im Zeichenmodus ({"art": "umkreisen", "an": true}) fängt sie die Maus, damit der Nutzer
etwas umkreisen kann, und meldet die Striche als JSON-Zeile {"art": "umkreis", "punkte": [[x, y], ...]} in echten
Bildschirm-Pixeln auf ihrer Standardausgabe. Das Fenster ist von Bildschirmfotos ausgenommen: Claude sieht weder Figur
noch Zeichnungen. Im Videomodus (dirigent/videomodus.py) ist es für Aufnahmen sichtbar und nimmt sich vor jedem eigenen Foto
kurz aus; Befehle mit "nr" beantwortet sie mit {"art": "antwort", "nr": ..., "ok": ...} auf der Standardausgabe.
Bühne und Figur sind am PC unter Windows gelaufen (Stand 21.12.2026). Der Videomodus (Antwortkanal, Ausblenden fürs Foto) lief
dort noch nie.
"""
from __future__ import annotations

import base64
import json
import math
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

WEB = Path(__file__).parent / "web"
PRAEFIX = "UMKREIS:"
MAX_PUNKTE = 4000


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


def lies_antwort_zeile(zeile: str) -> dict | None:
    """Eine Antwort der Bühne auf einen Befehl mit Nummer (Videomodus), sonst None."""
    try:
        d = json.loads(zeile)
    except (ValueError, TypeError):
        return None
    if not isinstance(d, dict) or d.get("art") != "antwort" or not isinstance(d.get("nr"), int) or isinstance(d.get("nr"), bool):
        return None
    return d


def seite() -> str:
    def lies(name): return (WEB / name).read_text(encoding="utf-8")
    html = lies("buehne.html")
    for marke, name in (("/*CSS*/", "buehne.css"), ("/*MARKEN_CSS*/", "marken.css"), ("/*FIGUREN_CSS*/", "figuren.css"), ("/*BLOB*/", "dirigent-blob.js"), ("/*MORPH*/", "morph.js"), ("/*TAFEL*/", "tafel.js"), ("/*MODELL*/", "modell.js"),
                         ("/*BUEHNE*/", "buehne.js"), ("/*MARKEN*/", "marken.js"), ("/*FIGUREN*/", "figuren.js")):
        html = html.replace(marke, lies(name).replace("</script", "<\\/script"))
    for marke, name in (("{{HAND}}", "PatrickHand-latin.woff2"), ("{{HAND_EXT}}", "PatrickHand-latin-ext.woff2")):  # die Seite darf nichts laden
        html = html.replace(marke, "data:font/woff2;base64," + base64.b64encode((WEB / name).read_bytes()).decode())
    return html


class Buehne:
    """Sendeseite im Hauptprogramm. Sendet nie blockierend; ohne Bühne gehen Befehle still verloren."""

    def __init__(self, an: bool = True, protokoll=None):
        self.prozess, self.protokoll = None, protokoll
        self.bei_umkreis = lambda punkte: None  # das Hauptprogramm setzt hier, was mit den Strichen des Nutzers geschieht
        self._post: queue.Queue = queue.Queue(maxsize=500)
        self._antworten: dict[int, dict] = {}  # Antworten der Bühne nach Nummer (frage)
        self._antwort_da = threading.Condition()
        self._nr = 0
        if an:
            try:
                self.prozess = subprocess.Popen([sys.executable, "-m", "dirigent.buehne"], stdin=subprocess.PIPE,
                                                stdout=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                                creationflags=0x08000000 if sys.platform == "win32" else 0)  # kein Konsolenfenster
                threading.Thread(target=self._schreiber, daemon=True).start()
                threading.Thread(target=self._leser, daemon=True).start()
            except OSError as e:
                self._melde(e)

    def _melde(self, e) -> None:
        if self.protokoll:
            self.protokoll.schreibe("buehne_weg", grund=str(e))

    @property
    def pid(self) -> set[int]:
        return {self.prozess.pid} if self.prozess else set()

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
        ende = time.monotonic() + frist
        with self._antwort_da:
            while nr not in self._antworten:
                rest = ende - time.monotonic()
                if rest <= 0:
                    return None
                self._antwort_da.wait(rest)
            return self._antworten.pop(nr)

    def sende(self, befehl: dict) -> None:
        if self.prozess:
            try:
                self._post.put_nowait(befehl)
            except queue.Full:
                pass

    def _leser(self) -> None:
        """Die Striche des Nutzers von der Bühne; kaputte Zeilen werden übergangen, ein Fehler im Rückruf stoppt das Lesen nicht."""
        prozess = self.prozess
        if prozess is None or prozess.stdout is None:
            return
        for zeile in prozess.stdout:
            antwort = lies_antwort_zeile(zeile)
            if antwort is not None:
                with self._antwort_da:
                    self._antworten[antwort["nr"]] = antwort
                    for alt in [n for n in self._antworten if n < antwort["nr"] - 50]:  # zu spät gekommene nie ewig aufheben
                        del self._antworten[alt]
                    self._antwort_da.notify_all()
                continue
            punkte = lies_umkreis_zeile(zeile)
            if punkte:
                try:
                    self.bei_umkreis(punkte)
                except Exception as e:  # noqa: BLE001
                    self._melde(e)

    def _schreiber(self) -> None:
        while (b := self._post.get()) is not None:
            try:
                self.prozess.stdin.write(json.dumps(b, ensure_ascii=False) + "\n")
                self.prozess.stdin.flush()
            except (OSError, ValueError) as e:
                self._melde(e)
                self.prozess = None
                return

    def ende(self) -> None:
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


def _maus_fangen(hwnd: int, an: bool) -> bool:
    """Windows: WS_EX_TRANSPARENT weg (Maus kommt an) oder wieder dazu (Maus geht durch). WS_EX_NOACTIVATE bleibt gesetzt,
    damit ein Klick zum Zeichnen das Fenster des Nutzers vorn nicht verdrängt. Gibt zurück, ob Windows die Änderung annahm."""
    import ctypes as C
    user32 = C.WinDLL("user32", use_last_error=True)
    lesen, schreiben, setze_pos = user32.GetWindowLongPtrW, user32.SetWindowLongPtrW, user32.SetWindowPos
    lesen.restype, lesen.argtypes = C.c_ssize_t, [C.c_void_p, C.c_int]
    schreiben.restype, schreiben.argtypes = C.c_ssize_t, [C.c_void_p, C.c_int, C.c_ssize_t]
    setze_pos.restype = C.c_int
    setze_pos.argtypes = [C.c_void_p, C.c_void_p, C.c_int, C.c_int, C.c_int, C.c_int, C.c_uint]
    GWL_EXSTYLE, WS_EX_TRANSPARENT, WS_EX_LAYERED, WS_EX_NOACTIVATE = -20, 0x20, 0x80000, 0x08000000
    stil = lesen(hwnd, GWL_EXSTYLE)
    neu = (stil & ~WS_EX_TRANSPARENT if an else stil | WS_EX_TRANSPARENT) | WS_EX_LAYERED | WS_EX_NOACTIVATE
    C.set_last_error(0)
    if schreiben(hwnd, GWL_EXSTYLE, neu) == 0 and C.get_last_error():
        return False
    setze_pos(hwnd, None, 0, 0, 0, 0, 0x0037)  # NOSIZE|NOMOVE|NOZORDER|NOACTIVATE|FRAMECHANGED: neuer Stil gilt sofort
    return (lesen(hwnd, GWL_EXSTYLE) & WS_EX_TRANSPARENT) == (0 if an else WS_EX_TRANSPARENT)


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

    app = QApplication(sys.argv[:1])
    bild = QWebEngineView()
    bild.setWindowTitle("Dirigent Bühne")
    bild.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput
                        | Qt.WindowDoesNotAcceptFocus | Qt.NoDropShadowWindowHint)
    bild.setAttribute(Qt.WA_TranslucentBackground)
    bild.setAttribute(Qt.WA_ShowWithoutActivating)
    bild.setAttribute(Qt.WA_TransparentForMouseEvents)
    stand = {"bereit": False, "maus": None, "ausgenommen": None, "links": 0, "oben": 0, "video": False, "verborgen": False}
    sys.stdout.reconfigure(encoding="utf-8")

    class Seite(QWebEnginePage):
        """Fängt die Konsolenzeile mit dem Strich des Nutzers ab und gibt sie in echten Pixeln ans Hauptprogramm weiter."""

        def javaScriptConsoleMessage(self, stufe, text, zeile, quelle):  # noqa: N802 (Qt-Name)
            if not isinstance(text, str) or not text.startswith(PRAEFIX):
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
    seite_obj.setBackgroundColor(QColor(0, 0, 0, 0))
    wartend: list[dict] = []

    def umkreisen(an: bool) -> None:
        """Zeichenmodus: das Fenster nimmt die Maus an. Qt-Attribut und Windows-Stil müssen beide umschalten."""
        for w in (bild, bild.focusProxy()):
            if w is not None:
                w.setAttribute(Qt.WA_TransparentForMouseEvents, not an)
        if sys.platform == "win32" and not _maus_fangen(int(bild.winId()), an):
            print("BUEHNE: Mausfang liess sich nicht umschalten", file=sys.stderr, flush=True)

    def ans_bild(b: dict) -> None:
        bild.page().runJavaScript(f"window.befehl({json.dumps(b)})")

    def affinitaet() -> bool:
        """Windows: von Aufnahmen ausgenommen (WDA_EXCLUDEFROMCAPTURE 0x11), ausser im Videomodus, solange kein Foto läuft
        (WDA_NONE 0). Gibt zurück, ob Windows es annahm. Anderswo gibt es keine Ausnahme: False."""
        if sys.platform != "win32":
            return False
        from . import windows as w
        wert = 0 if stand["video"] and not stand["verborgen"] else 0x11
        ok = bool(w.user32.SetWindowDisplayAffinity(int(bild.winId()), wert))
        stand["ausgenommen"] = ok and wert == 0x11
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

    def vorhang(b: dict) -> None:
        """Videomodus (dirigent/videomodus.py): "videomodus" an/aus, "verbergen" vor einem Foto (mit Antwort erst, wenn die
        Bühne wirklich ausgenommen ist), "zeigen" danach."""
        art = b.get("art")
        if art == "videomodus":
            stand["video"], stand["verborgen"] = bool(b.get("an")), False
            if sys.platform != "win32":  # aus: nichts zu tun; an: geht nur unter Windows
                antworte(b.get("nr"), ok=not stand["video"], **({"grund": "nur unter Windows"} if stand["video"] else {}))
                return
            ok = affinitaet() and (stand["video"] or frames_abwarten())
            antworte(b.get("nr"), ok=ok, **({} if ok else {"grund": "SetWindowDisplayAffinity"}))
        elif art == "verbergen":
            stand["verborgen"] = True
            if sys.platform != "win32":
                antworte(b.get("nr"), ok=False, grund="nur unter Windows")
                return
            ok = affinitaet() and stand["ausgenommen"] and frames_abwarten()
            antworte(b.get("nr"), ok=bool(ok), **({} if ok else {"grund": "nicht ausgenommen"}))
        elif art == "zeigen":
            stand["verborgen"] = False
            if sys.platform == "win32":
                affinitaet()

    def lege(b: dict) -> None:
        """Legt das Fenster in echten Pixeln auf einen Monitor. Ein Pixel kürzer, sonst hält Windows es für ein Vollbildspiel."""
        stand["links"], stand["oben"] = int(b["links"]), int(b["oben"])
        if sys.platform == "win32":
            from . import windows as w
            hwnd = int(bild.winId())
            w.user32.SetWindowPos(hwnd, w.H(-1), b["links"], b["oben"], b["breite"], b["hoehe"] - 1, 0x0050)
            if not affinitaet():
                print("BUEHNE: Das Fenster lässt sich nicht von Bildschirmfotos ausnehmen", file=sys.stderr, flush=True)
        else:
            bild.setGeometry(b["links"], b["oben"], b["breite"], b["hoehe"])

    def annehmen(zeile: str) -> None:
        try:
            b = json.loads(zeile)
        except ValueError:
            return
        if not isinstance(b, dict):
            return
        if b.get("art") in ("videomodus", "verbergen", "zeigen"):  # sofort, auch bevor die Seite geladen ist; nie an die Seite
            vorhang(b)
            return
        if b.get("art") == "schirm":
            lege(b)
        if b.get("art") == "umkreisen" and b.get("fangen"):  # nur noch auf Wunsch; sonst liest das Hauptprogramm die Maus
            umkreisen(bool(b.get("an")))
        if stand["bereit"]:
            ans_bild(b)
        else:
            wartend.append(b)

    def geladen(ok: bool) -> None:
        stand["bereit"] = ok
        for b in wartend:
            ans_bild(b)
        wartend.clear()

    def maus() -> None:
        if sys.platform == "win32":
            from . import windows as w
            p = w.POINT()
            w.user32.GetCursorPos(w.C.byref(p))
            ort = (p.x, p.y)
        else:
            ort = (QCursor.pos().x(), QCursor.pos().y())
        if stand["bereit"] and ort != stand["maus"]:
            stand["maus"] = ort
            ans_bild({"art": "maus", "x": ort[0], "y": ort[1]})

    post = Post()
    post.da.connect(annehmen)
    post.ende.connect(app.quit)  # Hauptprogramm weg: Fenster auch weg

    def leser() -> None:
        for zeile in sys.stdin:
            post.da.emit(zeile)
        post.ende.emit()

    sys.stdin.reconfigure(encoding="utf-8")
    uhr = QTimer()
    uhr.timeout.connect(maus)
    uhr.start(120)
    bild.loadFinished.connect(geladen)
    bild.setHtml(seite())
    bild.show()
    threading.Thread(target=leser, daemon=True).start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(haupt())
