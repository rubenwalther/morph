"""Das Testfenster für "Prüf dich" (selbsttest.py): ein eigenes Programm mit einem mehrzeiligen Feld, einem Passwortfeld, einem Knopf, einem ohne Namen, einem
bunten Ziel und viel leerem Grund. Nur dort wird geklickt, getippt, eingefügt und gezogen, nie in einem Programm des Nutzers.

Eigener Prozess wie die Bühne: Für Windows ist es ein fremdes Fenster, also läuft alles über denselben Weg wie sonst. Befehle kommen als
JSON-Zeilen auf der Standardeingabe; was eine "nr" hat, beantwortet es mit einer JSON-Zeile. Es merkt sich nur, was in ihm selbst geschieht. Geht
seine Eingabe zu oder dauert es zu lange, schliesst es sich selbst.
UNTER WINDOWS NOCH NIE GELAUFEN.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time

TITEL = "Morph Selbsttest"
FELD, PASSWORT, KNOPF = "Selbsttest Feld", "Selbsttest Passwort", "Selbsttest Knopf"
SYMBOL = "Selbsttest Symbol"  # nur ein Tooltip: Der Knopf selbst hat keinen Namen, wie in Paint und Discord
GRUND, ZIEL = (200, 204, 208), (255, 0, 170)  # RGB; das Ziel in einer Farbe, die sonst kaum vorkommt
LEBT_S = 240  # länger dauert kein Selbsttest: Danach schliesst es sich, auch wenn niemand mehr etwas sagt


def plan(b: int, h: int) -> dict[str, tuple[int, int, int, int]]:
    """Wo was liegt (links, oben, Breite, Höhe) in Seitenpixeln: links die Felder, unten rechts das Ziel, dazwischen leerer Grund."""
    return {"hinweis": (24, 18, max(b - 48, 100), 40), "feld": (24, 72, 360, 150), "passwort": (24, 240, 360, 36), "knopf": (24, 294, 200, 44), "symbol": (240, 294, 44, 44),
            "ziel": (max(b - 210, 400), max(h - 190, 60), 48, 48)}


def leer(b: int, h: int) -> tuple[int, int, int, int]:
    """Der leere Grund (links, oben, rechts, unten), in den gezeichnet und in dem gezogen wird."""
    return 410, 72, max(b - 230, 470), max(h - 210, 120)


class Testfenster:
    """Die Seite im Hauptprogramm. Jeder Fehler ist ein OSError mit Grund."""

    def __init__(self, befehl: list[str] | None = None):
        self.hwnd = self.pid = 0
        self._antworten: dict[int, dict] = {}
        self._da, self._nr, self._fehler = threading.Condition(), 0, []
        self.prozess = subprocess.Popen(befehl or [sys.executable, "-m", "dirigent.testfenster"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                                        creationflags=0x08000000 if sys.platform == "win32" else 0)  # kein Konsolenfenster
        threading.Thread(target=self._leser, daemon=True).start()
        threading.Thread(target=self._fehlerleser, daemon=True).start()

    def _leser(self) -> None:
        for zeile in self.prozess.stdout:
            try:
                d = json.loads(zeile)
                nr = int(d["nr"])
            except (ValueError, TypeError, KeyError):
                continue
            with self._da:
                self._antworten[nr] = d
                self._da.notify_all()
        with self._da:
            self._da.notify_all()

    def _fehlerleser(self) -> None:
        for zeile in self.prozess.stderr:
            self._fehler = [*self._fehler, zeile.strip()][-4:]

    def sende(self, art: str, **mehr) -> None:
        try:
            self.prozess.stdin.write(json.dumps({"art": art, **mehr}, ensure_ascii=False) + "\n")
            self.prozess.stdin.flush()
        except (OSError, ValueError) as e:
            raise OSError(f"Das Testfenster ist weg: {' '.join(self._fehler)[-200:] or type(e).__name__}") from None

    def frage(self, art: str, frist: float = 4.0, **mehr) -> dict:
        with self._da:
            self._nr += 1
            nr = self._nr
        self.sende(art, nr=nr, **mehr)
        ende = time.monotonic() + frist
        with self._da:
            while nr not in self._antworten:
                rest = ende - time.monotonic()
                if rest <= 0 or self.prozess.poll() is not None:
                    raise OSError(f"Das Testfenster antwortet nicht auf «{art}»: {' '.join(self._fehler)[-200:] or 'ohne Meldung'}")
                self._da.wait(min(rest, 0.2))
            antwort = self._antworten.pop(nr)
        if antwort.get("fehler"):
            raise OSError(f"Das Testfenster meldet bei «{art}»: {antwort['fehler']}")
        return antwort

    def zeige(self, hinweis: str) -> None:
        d = self.frage("zeige", 15.0, titel=TITEL, hinweis=hinweis)  # Qt lädt
        self.hwnd, self.pid = int(d["hwnd"]), int(d["pid"])

    def hinweis(self, text: str) -> None:
        self.sende("hinweis", text=text)

    def titel(self, text: str) -> None:
        self.frage("titel", titel=text)

    def leere(self) -> None:
        """Feld und Ereignisse von vorn."""
        self.frage("leere")

    def stand(self) -> dict:
        return self.frage("stand")

    def ende(self) -> None:
        try:
            self.prozess.stdin.close()
            self.prozess.wait(timeout=2)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            self.prozess.terminate()


def bediene(fenster, zeile: str) -> dict | None:
    """Ein Befehl an das Fenster, und die Antwort darauf (nur mit "nr"). fenster: das echte (haupt) oder eine Attrappe."""
    try:
        b = json.loads(zeile)
    except ValueError:
        return None
    if not isinstance(b, dict):
        return None
    art, aus = b.get("art"), {}
    try:
        if art == "zeige":
            aus = {"hwnd": fenster.zeige(str(b.get("titel", "")), str(b.get("hinweis", ""))), "pid": os.getpid()}
        elif art == "titel":
            fenster.setze_titel(str(b.get("titel", "")))
        elif art == "hinweis":
            fenster.setze_hinweis(str(b.get("text", "")))
        elif art == "leere":
            fenster.leere()
        elif art == "stand":
            aus = fenster.stand()
        elif art == "ablage":
            aus = fenster.ablage()
        else:
            aus = {"fehler": f"unbekannt: {art}"}
    except Exception as e:  # noqa: BLE001  eine Antwort kommt immer, sonst wartete das Hauptprogramm umsonst
        aus = {"fehler": f"{type(e).__name__}: {e}"[:200]}
    return {**aus, "nr": b["nr"]} if isinstance(b.get("nr"), int) else None


def haupt() -> int:
    import signal
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Strg+C beendet das Hauptprogramm, dieses Fenster folgt still
    from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
    from PySide6.QtGui import QColor, QPainter
    from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QWidget

    app = QApplication(sys.argv[:1])
    ereignisse: list[dict] = []

    class Fenster(QWidget):
        def __init__(self):
            super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
            self.text = QLabel(self)
            self.feld, self.passwort, self.knopf = QPlainTextEdit(self), QLineEdit(self), QPushButton(KNOPF, self)
            self.passwort.setEchoMode(QLineEdit.EchoMode.Password)
            self.symbol = QPushButton(self)
            self.symbol.setObjectName("SymbolToggle")
            self.symbol.setToolTip(SYMBOL)
            self.symbol.setCheckable(True)
            self.symbol.setChecked(True)
            for ding, name in ((self.feld, FELD), (self.passwort, PASSWORT), (self.knopf, KNOPF)):
                ding.setAccessibleName(name)
            self.setStyleSheet("QLabel{color:#11161d;font-size:16px;font-weight:600} QPlainTextEdit,QLineEdit{background:#ffffff;color:#11161d;"
                               "border:1px solid #6b7480} QPushButton{background:#e6edf5;color:#11161d;border:1px solid #6b7480}")
            self.resize(900, 560)

        def resizeEvent(self, _e):  # noqa: N802 (Qt-Name)
            p = plan(self.width(), self.height())
            for ding, name in ((self.text, "hinweis"), (self.feld, "feld"), (self.passwort, "passwort"), (self.knopf, "knopf"), (self.symbol, "symbol")):
                ding.setGeometry(*p[name])

        def paintEvent(self, _e):  # noqa: N802 (Qt-Name)
            maler = QPainter(self)
            maler.fillRect(self.rect(), QColor(*GRUND))
            maler.fillRect(*plan(self.width(), self.height())["ziel"], QColor(*ZIEL))
            maler.end()

        # -- was bediene() braucht
        def zeige(self, titel: str, hinweis: str) -> int:
            self.setWindowTitle(titel)
            self.text.setText(hinweis)
            self.show()
            self.raise_()
            self.activateWindow()
            self.feld.setFocus()
            return int(self.winId())

        def setze_titel(self, titel: str) -> None:
            self.setWindowTitle(titel)

        def setze_hinweis(self, text: str) -> None:
            self.text.setText(text)

        def leere(self) -> None:
            self.feld.clear()
            ereignisse.clear()

        def stand(self) -> dict:
            return {"dpr": float(self.devicePixelRatioF()), "breite": self.width(), "hoehe": self.height(), "text": self.feld.toPlainText(),
                    "ereignisse": list(ereignisse), **{k: list(v) for k, v in plan(self.width(), self.height()).items() if k != "hinweis"}}

        def ablage(self) -> dict:
            """Welches Bild ein anderes Programm in der Zwischenablage sieht: Grösse und Farbe in der Mitte."""
            bild = QApplication.clipboard().image()
            if bild.isNull():
                return {"bild": None}
            farbe = bild.pixelColor(bild.width() // 2, bild.height() // 2)
            return {"bild": [bild.width(), bild.height()], "farbe": [farbe.red(), farbe.green(), farbe.blue()]}

    fenster = Fenster()

    class Merker(QObject):
        """Klicks und Escape in diesem Fenster, in der Reihenfolge, in der sie ankommen."""
        ARTEN = {QEvent.Type.MouseButtonPress: "runter", QEvent.Type.MouseButtonDblClick: "runter", QEvent.Type.MouseButtonRelease: "hoch"}

        def eventFilter(self, ding, e):  # noqa: N802 (Qt-Name)
            if ding.isWindowType():  # nur einmal, beim Fenster selbst; danach geht dasselbe Ereignis noch an die Felder darin
                if (art := self.ARTEN.get(e.type())) is not None:
                    ereignisse.append({"art": art, "x": e.position().x(), "y": e.position().y()})
                elif e.type() == QEvent.Type.KeyPress and e.key() == Qt.Key.Key_Escape:
                    ereignisse.append({"art": "esc"})
            return False
    merker = Merker()
    app.installEventFilter(merker)

    class Post(QObject):
        da = Signal(str)
        ende = Signal()

    def annehmen(zeile: str) -> None:
        antwort = bediene(fenster, zeile)
        if antwort is not None:
            sys.stdout.write(json.dumps(antwort, ensure_ascii=False) + "\n")
            sys.stdout.flush()

    post = Post()
    post.da.connect(annehmen)
    post.ende.connect(app.quit)
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")

    def leser() -> None:
        for zeile in sys.stdin:
            post.da.emit(zeile)
        post.ende.emit()  # Hauptprogramm weg oder fertig: Fenster auch weg
    threading.Thread(target=leser, daemon=True).start()
    QTimer.singleShot(LEBT_S * 1000, app.quit)
    return app.exec()


if __name__ == "__main__":
    sys.exit(haupt())
