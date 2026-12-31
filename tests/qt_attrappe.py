"""PySide6 fehlt unter Linux. Hier steht so viel davon, wie die App braucht: Fenster, Menü, Zeitgeber und Signale im Speicher, und statt Qt WebEngine ein echter Browser (Playwright),
in dem die echte Seite läuft. So lässt sich app.main() ganz durchspielen. Was es hier nicht gibt, fällt auf: Kein Name wird stillschweigend geschluckt."""
from __future__ import annotations

import heapq
import itertools
import sys
import threading
import time
import types
from types import SimpleNamespace as N


class Schleife:
    """Die Ereignisschleife. laufe(bis): bis bis() wahr ist oder die Zeit um ist."""
    def __init__(self): self.post, self.uhren, self.nr, self.thread, self.zu, self.browser, self.fenster, self.meldungen, self.tray, self.dialog = [], [], itertools.count(), threading.get_ident(), False, None, None, [], None, {}
    def lege(self, f): self.post.append(f)
    def in_ms(self, ms, f):
        u = [time.monotonic() + ms / 1000, next(self.nr), f, True]
        heapq.heappush(self.uhren, u)
        return u

    def laufe(self, bis=lambda: False, s: float = 20.0) -> bool:
        ende = time.monotonic() + s
        while time.monotonic() < ende and not self.zu:
            while self.post:
                self.post.pop(0)()
            while self.uhren and self.uhren[0][0] <= time.monotonic():
                u = heapq.heappop(self.uhren)
                if u[3]:
                    u[3] = False
                    u[2]()
            if self.fenster is not None and self.fenster.pg is not None:
                self.fenster.pg.evaluate("0")  # holt, was die Seite inzwischen schrieb
            if not self.post and bis():
                return True
            time.sleep(0.02)
        return bis()


def lade(monkeypatch, browser=None) -> Schleife:
    """Legt die Attrappe unter den Namen PySide6 und gibt die Schleife. browser: von Playwright; None: Die Seite lädt nie."""
    s = Schleife()
    s.browser, s.mouse = browser, (5, 5)

    class Gebunden:
        def __init__(self): self.wer = []
        def connect(self, f): self.wer.append(f)
        def emit(self, *a):
            for f in list(self.wer):
                (lambda f=f: f(*a))() if threading.get_ident() == s.thread else s.lege(lambda f=f: f(*a))

    class Signal:
        def __init__(self, *a): self.name = ""
        def __set_name__(self, k, name): self.name = "_sig_" + name
        def __get__(self, o, k=None): return o.__dict__.setdefault(self.name, Gebunden())

    class QObject:
        def __init__(self, *a): pass

    class QTimer(QObject):
        timeout = Signal()
        def __init__(self, eltern=None, singleShot=False, interval=0): self.ms, self.u = interval, None
        def start(self, ms=None):
            self.stop()
            self.u = s.in_ms(self.ms if ms is None else ms, self.timeout.emit)
        def stop(self):
            if self.u:
                self.u[3] = False
        def isActive(self): return bool(self.u and self.u[3])
        @staticmethod
        def singleShot(ms, f): s.in_ms(ms, f)

    class QUrl:
        def __init__(self, t): self.t = t
        @staticmethod
        def fromLocalFile(p): return QUrl("file://" + str(p))
        def isLocalFile(self): return self.t.startswith("file://")
        def toLocalFile(self): return self.t.removeprefix("file://").split("#")[0].split("?")[0]
        def setQuery(self, f): self.t += "?" + f
        def scheme(self): return self.t.split(":")[0]

    QEvent = N(Type=N(WindowStateChange=105))

    class QPalette:
        ColorRole = N(Window=10, WindowText=0)
        def __init__(self, p=None): self.farben = dict(p.farben) if p else {}
        def setColor(self, rolle, farbe): self.farben[rolle] = farbe

    class QWidget(QObject):
        def __init__(self, eltern=None): self.masse_, self.place, self.open, self.title, self.stand_ = (0, 0), (100, 100), False, "", 0  # stand_: 1 minimiert, 2 gross
        def setWindowTitle(self, t): self.title = t
        def setWindowIcon(self, i): pass
        def setObjectName(self, n): self.name = n
        def setStyleSheet(self, t): assert t.startswith(f"#{self.name}{{")  # sonst erben es die Dialoge
        def palette(self): return self.__dict__.setdefault("palette_", QPalette())
        def setPalette(self, p): self.palette_ = p
        def devicePixelRatioF(self): return 1.0
        def changeEvent(self, e): pass
        def setAttribute(self, w, an=True): pass
        def setMinimumSize(self, b, h): self.mindestens = (b, h)
        def resize(self, b, h):
            b, h = self.masse_ = tuple(map(max, (b, h), getattr(self, "mindestens", (0, 0))))
            if (kind := getattr(self, "web_view", None)) is not None and kind.pg is not None:
                kind.pg.set_viewport_size({"width": b, "height": h})
        def width(self): return self.masse_[0]
        def height(self): return self.masse_[1]
        def x(self): return self.place[0]
        def y(self): return self.place[1]
        def move(self, x, y): self.place = (x, y)
        def geometry(self): return N(x=lambda: self.place[0] + 8, y=lambda: self.place[1] + 31, width=self.width, height=self.height)  # innen, ohne Rand und Titelleiste
        def setGeometry(self, x, y, b, h):
            self.place = (x - 8, y - 31)
            self.resize(b, h)
        def screen(self): return next((f for f in alle() if f.da(self.place)), alle()[0])
        def isVisible(self): return self.open
        def isMaximized(self): return bool(self.stand_ & 2)
        def isMinimized(self): return bool(self.stand_ & 1)
        def windowState(self): return self.stand_
        def setWindowState(self, z):
            war, self.stand_ = self.stand_, z
            if war != z:
                self.changeEvent(N(type=lambda: QEvent.Type.WindowStateChange))
        def show(self): self.open = True
        def showNormal(self):  # hebt beides auf, minimiert und gross
            self.open = True
            self.setWindowState(0)
        def hide(self): self.open = False
        def showMinimized(self):
            self.open = True
            self.setWindowState(self.stand_ | 1)
        def raise_(self): pass
        def activateWindow(self): self.vorn = True
        def isActiveWindow(self): return self.open and getattr(self, "vorn", False)
        def winId(self): return 7
        def close(self):
            """Wie Qt: angenommen, ausser closeEvent lehnt ab. True: Es ist zu."""
            ab = []
            self.closeEvent(N(ignore=lambda: ab.append(1), accept=ab.clear))
            if not ab:
                self.open = False
            return not ab

    class QWebEngineUrlRequestInterceptor(QObject):
        pass

    class QWebEngineProfile(QObject):
        def setUrlRequestInterceptor(self, w): self.waechter = w

    class QWebEngineSettings:
        WebAttribute = N(LocalContentCanAccessRemoteUrls=1, JavascriptCanOpenWindows=2, PluginsEnabled=3)

    class QWebEnginePage(QObject):
        LifecycleState = N(Active=0, Frozen=1, Discarded=2)
        renderProcessTerminated = Signal()
        def __init__(self, profil, eltern): self.profil, self.view, self.stand, self.rules = profil, eltern, 0, {}
        def setBackgroundColor(self, f): self.reason = f
        def settings(self): return N(setAttribute=self.rules.__setitem__)
        def setLifecycleState(self, w): self.stand = w
        def runJavaScript(self, js, welt=0, danach=None):
            wert = self.view.pg.evaluate(js if danach else js + ";0")
            if danach:
                s.lege(lambda: danach(wert))

    class QWebEngineView(QWidget):
        def __init__(self, eltern=None):
            super().__init__()
            self.pg, self.geladen, self.eltern, s.fenster = None, 0, eltern, self
        def setContextMenuPolicy(self, w): pass
        def setPage(self, p): self.blatt = p
        def load(self, url):
            self.geladen += 1
            assert self.blatt.acceptNavigationRequest(url, 0, True) and self.blatt.createWindow(0) is None
            if s.browser is None:
                return
            if self.pg is None:
                self.pg = s.browser.new_page(viewport={"width": 520, "height": 580})
                self.pg.fehler, self.pg.zeilen = [], []
                self.pg.on("pageerror", lambda e: self.pg.fehler.append(str(e)))
                self.pg.on("console", self._konsole)
            self.pg.goto(url.t)
        def _konsole(self, m):
            self.pg.zeilen.append(m.text)
            s.lege(lambda: self.blatt.javaScriptConsoleMessage(0, m.text, 1, ""))

    class QAction(QObject):
        triggered = Signal()
        def __init__(self, text, eltern=None): self.text, self.visible, self.an, self.haken = text, True, True, False
        def setText(self, t): self.text = t
        def setEnabled(self, an): self.an = an
        def setCheckable(self, an): pass
        def setChecked(self, an): self.haken = an
        def isChecked(self): return self.haken
        def setVisible(self, an): self.visible = an

    class QMenu(QObject):
        aboutToShow = Signal()
        def __init__(self, titel=""): self.eintraege, self.tat, self.auf = [], QAction(titel), 0
        def addAction(self, a): self.eintraege.append(a)
        def addSeparator(self): pass
        def addMenu(self, titel):
            m = QMenu(titel)
            self.eintraege.append(m.tat)
            return m
        def menuAction(self): return self.tat
        def setTitle(self, t): self.tat.text = t
        def winId(self): return 8
        def popup(self, ort): self.auf += 1
        def visible(self): return [a.text for a in self.eintraege if a.visible]
        def click(self, text): next(a for a in self.eintraege if a.text == text and a.visible).triggered.emit(False)

    class QSystemTrayIcon(QObject):
        activated, messageClicked = Signal(), Signal()
        ActivationReason, MessageIcon = N(DoubleClick=2, Trigger=3), N(Information=1, Warning=2, Critical=3)
        def __init__(self, icon): s.tray = self
        def setToolTip(self, t): self.tipp = t
        def setContextMenu(self, m): self.menue = m
        def show(self): pass
        def hide(self): pass
        def setIcon(self, i): pass
        def showMessage(self, titel, text, art=0, ms=0): s.meldungen.append(text)

    class QApplication(QObject):
        ablage = [""]
        setAttribute = staticmethod(lambda *a: None)
        clipboard = staticmethod(lambda: N(setText=lambda t: QApplication.ablage.__setitem__(0, t)))
        aboutToQuit = Signal()
        def __init__(self, argv): s.app = self
        def setQuitOnLastWindowClosed(self, an): pass
        def setApplicationName(self, n): pass
        def quit(self):
            """Qt 6 schliesst zuerst jedes offene Fenster, und lehnt eines ab, endet die App nicht ("The request may be ignored ... if one of its windows can't be closed")."""
            w = s.fenster.eltern if s.fenster is not None else None
            if w is not None and w.isVisible() and not w.close():
                return
            s.zu = True
            self.aboutToQuit.emit()
        def windows_faehrt_herunter(self):  # WM_ENDSESSION: zuerst das Signal, dann quit()
            self.aboutToQuit.emit()
            self.quit()
        def exec(self):
            s.spiel(s)
            return 0

    class QMessageBox(QObject):
        Icon = N(Information=1)
        information = staticmethod(lambda eltern, titel, text: s.dialog.setdefault("hinweise", []).append(text))
        def __init__(self, art, titel, text): self.title = titel
        def setDetailedText(self, t): s.dialog["details"] = t
        def exec(self): s.dialog["offen"] = self.title

    class QInputDialog(QObject):
        getText = staticmethod(lambda *a: (s.dialog.get("text", ""), bool(s.dialog.get("text"))))
        getItem = staticmethod(lambda *a: ("", False))

    class QLocalSocket(QObject):
        def connectToServer(self, n): pass
        def waitForConnected(self, ms): return False

    class QLocalServer(QObject):
        newConnection = Signal()
        removeServer = staticmethod(lambda n: None)
        def listen(self, n): pass
        def nextPendingConnection(self): return None

    qt = N(WidgetAttribute=N(WA_ShowWithoutActivating=1), ContextMenuPolicy=N(NoContextMenu=0), ApplicationAttribute=N(AA_ShareOpenGLContexts=1), WindowState=N(WindowMinimized=1))
    flaeche = lambda x, y, b, h: N(availableGeometry=lambda: N(x=lambda: x, y=lambda: y, width=lambda: b, height=lambda: h), da=lambda p: x <= p[0] < x + b and y <= p[1] < y + h)  # noqa: E731
    s.schirme = [(0, 0, 1920, 1040)]  # die Bildschirme, die es gerade gibt
    alle = lambda: [flaeche(*f) for f in s.schirme]  # noqa: E731
    schirme = N(screens=alle, primaryScreen=lambda: alle()[0], screenAt=lambda p: next((f for f in alle() if f.da(p)), None))
    lage = type("QVBoxLayout", (QObject,), {"setContentsMargins": lambda self, *a: None, "addWidget": lambda self, w: None})
    for name, inhalt in {"PySide6": {}, "PySide6.QtCore": {"QCoreApplication": N(instance=lambda: None), "QEvent": QEvent, "QObject": QObject, "Qt": qt, "QTimer": QTimer, "Signal": Signal, "QUrl": QUrl, "QBuffer": None, "QRect": None},
                         "PySide6.QtGui": {"QAction": QAction, "QCursor": N(pos=lambda: s.mouse), "QColor": str, "QGuiApplication": schirme, "QPalette": QPalette}, "PySide6.QtNetwork": {"QLocalServer": QLocalServer, "QLocalSocket": QLocalSocket},
                         "PySide6.QtWidgets": {"QApplication": QApplication, "QInputDialog": QInputDialog, "QLineEdit": N(EchoMode=N(Password=2)), "QMenu": QMenu, "QMessageBox": QMessageBox, "QSystemTrayIcon": QSystemTrayIcon,
                                               "QVBoxLayout": lage, "QWidget": QWidget},
                         "PySide6.QtWebEngineCore": {"QWebEnginePage": QWebEnginePage, "QWebEngineProfile": QWebEngineProfile, "QWebEngineSettings": QWebEngineSettings, "QWebEngineUrlRequestInterceptor": QWebEngineUrlRequestInterceptor},
                         "PySide6.QtWebEngineWidgets": {"QWebEngineView": QWebEngineView}}.items():
        m = types.ModuleType(name)
        m.__dict__.update(inhalt)
        monkeypatch.setitem(sys.modules, name, m)
    return s
