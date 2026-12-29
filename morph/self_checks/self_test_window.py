"""The test window for "Prüf dich" (self_test.py): a program of its own with a field of several
lines, a password field, a button, one without a name, a coloured target and much empty
background. Only there things are clicked, typed, inserted and dragged, never in a program of the
user.

A process of its own like the stage: for Windows it is a foreign window, so everything goes the same
way as usual. Commands come as JSON lines on standard input; what has a "nr" is answered with a JSON
line. It only remembers what happens inside itself. If its input closes or it takes too long, it
closes itself.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from typing import Any

TITLE = "Morph Selbsttest"
FIELD, PASSWORD, BUTTON = "Selbsttest Feld", "Selbsttest Passwort", "Selbsttest Knopf"
ICON = "Selbsttest Symbol"  # only a tooltip: the button itself has no name, as in Paint and Discord
# RGB; the target in a colour that hardly occurs otherwise
BACKGROUND, TARGET = (200, 204, 208), (255, 0, 170)
# no self-test takes longer: after that it closes, even if nobody says anything any more
LIVES_S = 240


def layout(width: int, height: int) -> dict[str, tuple[int, int, int, int]]:
    """Where what lies (left, top, width, height) in page pixels: the fields on the left, the target
    at the bottom right, empty background in between.
    """
    return {
        "hinweis": (24, 18, max(width - 48, 100), 40),
        "feld": (24, 72, 360, 150),
        "passwort": (24, 240, 360, 36),
        "knopf": (24, 294, 200, 44),
        "symbol": (240, 294, 44, 44),
        "ziel": (max(width - 210, 400), max(height - 190, 60), 48, 48),
    }


def empty_area(width: int, height: int) -> tuple[int, int, int, int]:
    """The empty background (left, top, right, bottom) in which things are drawn and dragged."""
    return 410, 72, max(width - 230, 470), max(height - 210, 120)


class SelfTestWindow:
    """The side in the main program. Every failure is an OSError with a reason."""

    def __init__(self, command: list[str] | None = None) -> None:
        self.hwnd = self.pid = 0
        self._answers: dict[int, dict] = {}
        self._arrived, self._number = threading.Condition(), 0
        self._errors: list[str] = []
        self.process: Any = subprocess.Popen(
            command or [sys.executable, "-m", "morph.self_checks.self_test_window"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            # no console window
            creationflags=0x08000000 if sys.platform == "win32" else 0,
        )
        threading.Thread(target=self._read_answers, daemon=True).start()
        threading.Thread(target=self._read_errors, daemon=True).start()

    def _read_answers(self) -> None:
        for line in self.process.stdout:
            try:
                data = json.loads(line)
                number = int(data["nr"])
            except (ValueError, TypeError, KeyError):
                continue
            with self._arrived:
                self._answers[number] = data
                self._arrived.notify_all()
        with self._arrived:
            self._arrived.notify_all()

    def _read_errors(self) -> None:
        for line in self.process.stderr:
            self._errors = [*self._errors, line.strip()][-4:]

    def send(self, kind: str, **fields: Any) -> None:
        try:
            self.process.stdin.write(json.dumps({"art": kind, **fields}, ensure_ascii=False) + "\n")
            self.process.stdin.flush()
        except (OSError, ValueError) as error:
            raise OSError(
                f"Das Testfenster ist weg: {' '.join(self._errors)[-200:] or type(error).__name__}"
            ) from None

    def ask(self, kind: str, wait_s: float = 4.0, **fields: Any) -> dict:
        with self._arrived:
            self._number += 1
            number = self._number
        self.send(kind, nr=number, **fields)
        end = time.monotonic() + wait_s
        with self._arrived:
            while number not in self._answers:
                rest = end - time.monotonic()
                if rest <= 0 or self.process.poll() is not None:
                    raise OSError(
                        f"Das Testfenster antwortet nicht auf «{kind}»: "
                        f"{' '.join(self._errors)[-200:] or 'ohne Meldung'}"
                    )
                self._arrived.wait(min(rest, 0.2))
            answer = self._answers.pop(number)
        if answer.get("fehler"):
            raise OSError(f"Das Testfenster meldet bei «{kind}»: {answer['fehler']}")
        return answer

    def show_page(self, hint: str) -> None:
        data = self.ask("zeige", 15.0, titel=TITLE, hinweis=hint)  # Qt is loading
        self.hwnd, self.pid = int(data["hwnd"]), int(data["pid"])

    def hint(self, text: str) -> None:
        self.send("hinweis", text=text)

    def title(self, text: str) -> None:
        self.ask("titel", titel=text)

    def clear(self) -> None:
        """Field and events from the start."""
        self.ask("leere")

    def state(self) -> dict:
        return self.ask("stand")

    def close(self) -> None:
        try:
            self.process.stdin.close()
            self.process.wait(timeout=2)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            self.process.terminate()


def operate(window: Any, line: str) -> dict | None:
    """One command to the window, and the answer to it (only with "nr").

    window: the real one (main) or a stand-in.
    """
    try:
        command = json.loads(line)
    except ValueError:
        return None
    if not isinstance(command, dict):
        return None
    kind, out = command.get("art"), {}
    try:
        if kind == "zeige":
            out = {
                "hwnd": window.show_page(
                    str(command.get("titel", "")), str(command.get("hinweis", ""))
                ),
                "pid": os.getpid(),
            }
        elif kind == "titel":
            window.set_title(str(command.get("titel", "")))
        elif kind == "hinweis":
            window.set_hint(str(command.get("text", "")))
        elif kind == "leere":
            window.clear()
        elif kind == "stand":
            out = window.state()
        elif kind == "ablage":
            out = window.clipboard_image()
        else:
            out = {"fehler": f"unbekannt: {kind}"}
    # an answer always comes, otherwise the main program would wait for nothing
    except Exception as error:  # noqa: BLE001
        out = {"fehler": f"{type(error).__name__}: {error}"[:200]}
    return {**out, "nr": command["nr"]} if isinstance(command.get("nr"), int) else None


def main() -> int:
    import signal

    # Ctrl+C ends the main program, this window follows silently
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
    from PySide6.QtGui import QColor, QPainter
    from PySide6.QtWidgets import (
        QApplication,
        QLabel,
        QLineEdit,
        QPlainTextEdit,
        QPushButton,
        QWidget,
    )

    app = QApplication(sys.argv[:1])
    events: list[dict] = []

    class Window(QWidget):
        def __init__(self) -> None:
            super().__init__(
                None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
            )
            self.text = QLabel(self)
            self.field, self.password, self.button = (
                QPlainTextEdit(self),
                QLineEdit(self),
                QPushButton(BUTTON, self),
            )
            self.password.setEchoMode(QLineEdit.EchoMode.Password)
            self.icon = QPushButton(self)
            self.icon.setObjectName("SymbolToggle")
            self.icon.setToolTip(ICON)
            self.icon.setCheckable(True)
            self.icon.setChecked(True)
            for item, name in (
                (self.field, FIELD),
                (self.password, PASSWORD),
                (self.button, BUTTON),
            ):
                item.setAccessibleName(name)
            self.setStyleSheet(
                "QLabel{color:#11161d;font-size:16px;font-weight:600} "
                "QPlainTextEdit,QLineEdit{background:#ffffff;color:#11161d;"
                "border:1px solid #6b7480} QPushButton{background:#e6edf5;color:#11161d;"
                "border:1px solid #6b7480}"
            )
            self.resize(900, 560)

        def resizeEvent(self, _e: Any) -> None:  # noqa: N802 (a name of Qt)
            layout_now = layout(self.width(), self.height())
            for item, name in (
                (self.text, "hinweis"),
                (self.field, "feld"),
                (self.password, "passwort"),
                (self.button, "knopf"),
                (self.icon, "symbol"),
            ):
                item.setGeometry(*layout_now[name])

        def paintEvent(self, _e: Any) -> None:  # noqa: N802 (a name of Qt)
            painter = QPainter(self)
            painter.fillRect(self.rect(), QColor(*BACKGROUND))
            painter.fillRect(*layout(self.width(), self.height())["ziel"], QColor(*TARGET))
            painter.end()

        # -- what operate() needs -----------------------------------------------------------------
        def show_page(self, title: str, hint: str) -> int:
            self.setWindowTitle(title)
            self.text.setText(hint)
            self.show()
            self.raise_()
            self.activateWindow()
            self.field.setFocus()
            return int(self.winId())

        def set_title(self, title: str) -> None:
            self.setWindowTitle(title)

        def set_hint(self, text: str) -> None:
            self.text.setText(text)

        def clear(self) -> None:
            self.field.clear()
            events.clear()

        def state(self) -> dict:
            return {
                "dpr": float(self.devicePixelRatioF()),
                "breite": self.width(),
                "hoehe": self.height(),
                "text": self.field.toPlainText(),
                "ereignisse": list(events),
                **{
                    key: list(value)
                    for key, value in layout(self.width(), self.height()).items()
                    if key != "hinweis"
                },
            }

        def clipboard_image(self) -> dict:
            """Which image another program sees on the clipboard: size and colour in the middle."""
            image = QApplication.clipboard().image()
            if image.isNull():
                return {"bild": None}
            colour = image.pixelColor(image.width() // 2, image.height() // 2)
            return {
                "bild": [image.width(), image.height()],
                "farbe": [colour.red(), colour.green(), colour.blue()],
            }

    window = Window()

    class Recorder(QObject):
        """Clicks and Escape in this window, in the order in which they arrive."""

        KINDS = {
            QEvent.Type.MouseButtonPress: "runter",
            QEvent.Type.MouseButtonDblClick: "runter",
            QEvent.Type.MouseButtonRelease: "hoch",
        }

        def eventFilter(self, item: Any, event: Any) -> bool:  # noqa: N802 (a name of Qt)
            # only once, at the window itself; after that the same event also goes to the fields
            # inside
            if item.isWindowType():
                if (kind := self.KINDS.get(event.type())) is not None:
                    events.append(
                        {"art": kind, "x": event.position().x(), "y": event.position().y()}
                    )
                elif event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
                    events.append({"art": "esc"})
            return False

    recorder = Recorder()
    app.installEventFilter(recorder)

    class Mail(QObject):
        arrived = Signal(str)
        ended = Signal()

    def receive(line: str) -> None:
        answer = operate(window, line)
        if answer is not None:
            sys.stdout.write(json.dumps(answer, ensure_ascii=False) + "\n")
            sys.stdout.flush()

    mail = Mail()
    mail.arrived.connect(receive)
    mail.ended.connect(app.quit)
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

    def read_input() -> None:
        for line in sys.stdin:
            mail.arrived.emit(line)
        mail.ended.emit()  # main program gone or finished: the window goes too

    threading.Thread(target=read_input, daemon=True).start()
    QTimer.singleShot(LIVES_S * 1000, app.quit)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
