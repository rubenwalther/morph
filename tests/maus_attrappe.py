"""Windows, soweit es um die Maus geht: Fenster, Fang (WH_MOUSE_LL) und SendInput. Nicht netter als das echte: Der Fang geht nur in einem Faden mit Nachrichtenschleife,
antwortet er zu langsam, übergeht ihn Windows und wirft ihn nach ein paar Malen still hinaus; über einem Fenster mit mehr Rechten sieht er nichts; Windows kann ihn auch ablehnen."""
import ctypes as C
import functools
import importlib.util
import queue
import threading
import types
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
RUNTER, HOCH, BEWEGT = 0x0201, 0x0202, 0x0200
DURCH = 0x20 | 0x80000


class Fenster:
    def __init__(self, hwnd, kasten, stil=0, hoeher=False, ebene=False):
        self.hwnd, self.kasten, self.stil, self.hoeher, self.ebene, self.clicks = hwnd, kasten, stil, hoeher, ebene, []

    def da(self, x, y):
        l, o, r, u = self.kasten
        return l <= x < r and o <= y < u


class User32:
    """fenster: das oberste zuerst. Ein Klick geht an das erste, das nicht durchklickbar ist, und holt es nach vorn."""
    ZEIT_S, GEDULD = 0.3, 3  # LowLevelHooksTimeout, und so oft sieht Windows zu

    def __init__(self, *fenster):
        self.fenster, self.vorn, self.place, self.zeigt, self.keys = list(fenster), 0, (0, 0), 1, set()
        self.faenge, self.erlaubt, self.hinausgeworfen, self.gesetzt = [], True, 0, 0  # (griff, rueckruf, Faden)
        self._post, self._nr, self.gesendet = {}, 0, []
        for name in [n for n in dir(type(self)) if n[0].isupper() and callable(getattr(self, n))]:  # wie bei ctypes: Jede Funktion nimmt restype und argtypes an
            setattr(self, name, functools.partial(getattr(self, name)))

    # -- Fenster --
    def _f(self, hwnd): return next(f for f in self.fenster if f.hwnd == hwnd)
    def GetWindowLongPtrW(self, hwnd, was): return self._f(hwnd).stil
    def SetWindowLongPtrW(self, hwnd, was, wert): alt, self._f(hwnd).stil = self._f(hwnd).stil, wert; return alt
    def SetWindowPos(self, *a): return 1
    def GetForegroundWindow(self): return self.vorn
    def GetAncestor(self, hwnd, was): return hwnd
    def WindowFromPoint(self, p): return next((f.hwnd for f in self.fenster if f.da(p.x, p.y) and f.stil & DURCH != DURCH), None)

    def GetWindow(self, hwnd, was):
        """GW_HWNDNEXT. Was in einer höheren Ebene liegt (Startmenü), kommt in dieser Reihe gar nicht vor."""
        assert was == 2
        reihe = [f.hwnd for f in self.fenster if not f.ebene]
        i = reihe.index(hwnd) + 1
        return reihe[i] if i < len(reihe) else None

    def GetCursorInfo(self, ref):
        ref._obj.flags = self.zeigt
        return 1

    def GetCursorPos(self, ref):
        ref._obj.x, ref._obj.y = self.place
        return 1

    def GetAsyncKeyState(self, vk): return 0x8000 if vk in self.keys else 0
    def GetSystemMetrics(self, i): return {76: -1680, 77: 0, 78: 5120, 79: 1440}[i]
    def MapVirtualKeyW(self, vk, art): return 0

    # -- Nachrichtenschleife --
    def _schlange(self, faden=None): return self._post.setdefault(faden or threading.get_ident(), queue.Queue())

    def SetTimer(self, hwnd, nr, ms, f):
        ich, s, aus = threading.get_ident(), self._schlange(), threading.Event()

        def tick():
            while not aus.wait(ms / 1000):
                s.put(("uhr", None))
        threading.Thread(target=tick, daemon=True).start()
        self._uhren = getattr(self, "_uhren", {})
        self._uhren[ich] = aus
        return ich

    def KillTimer(self, hwnd, nr): self._uhren.pop(nr).set(); return 1

    def GetMessageW(self, ref, *a):
        """Kehrt nur für Nachrichten zurück. Den Fang ruft Windows, während der Faden hier wartet."""
        while True:
            art, tue = self._schlange().get()
            if art == "fang":
                tue()
            else:
                return 0 if art == "ende" else 1

    def PostThreadMessageW(self, faden, *a): self._schlange(faden).put(("ende", None)); return 1

    # -- Fang --
    def SetWindowsHookExW(self, art, rueckruf, modul, faden):
        assert art == 14
        if not self.erlaubt:
            return None
        self._nr += 1
        self.gesetzt += 1
        self.faenge.insert(0, [self._nr, rueckruf, threading.get_ident(), 0])  # der jüngste kommt zuerst dran
        return self._nr

    def UnhookWindowsHookEx(self, griff):
        self.faenge = [f for f in self.faenge if f[0] != griff]
        return 1

    def CallNextHookEx(self, *a): return 0

    def _gefangen(self, nachricht, x, y, flaggen):
        for fang in list(self.faenge):
            griff, rueckruf, faden, versaeumt = fang
            info, antwort = Struktur((x, y), 0, flaggen, 0, 0), queue.Queue()
            self._schlange(faden).put(("fang", lambda r=rueckruf, i=info, q=antwort: q.put(r(0, nachricht, C.addressof(i)))))
            try:
                if antwort.get(timeout=self.ZEIT_S):
                    return True
            except queue.Empty:
                fang[3] += 1
                if fang[3] >= self.GEDULD:
                    self.UnhookWindowsHookEx(griff)
                    self.hinausgeworfen += 1
        return False

    # -- die Maus --
    def mouse(self, nachricht, x, y, flaggen=0):
        """Ein Ereignis, von der Hand (flaggen 0) oder eingespielt (1). Gibt, welches Fenster den Klick bekam."""
        if nachricht == BEWEGT:
            self.place = (x, y)
        ziel = next((f for f in self.fenster if f.da(x, y) and f.stil & DURCH != DURCH), None)
        if not (ziel is not None and ziel.hoeher) and self._gefangen(nachricht, x, y, flaggen):
            return None
        if ziel is not None and nachricht != BEWEGT:
            ziel.clicks.append((nachricht, x, y))
            if nachricht == RUNTER:
                self.vorn = ziel.hwnd
        return ziel

    def SetCursorPos(self, x, y): self.place = (x, y); return 1

    def SendInput(self, n, feld, groesse):
        for e in feld:
            if e.type == 0:
                f, (l, o, b, h) = e.u.mi.dwFlags, (-1680, 0, 5120, 1440)
                x, y = (l + e.u.mi.dx * b // 65536, o + e.u.mi.dy * h // 65536) if f & 0x8000 else self.place
                for flagge, nachricht in ((0x0001, BEWEGT), (0x0002, RUNTER), (0x0004, HOCH)):
                    if f & flagge:
                        self.mouse(nachricht, x, y, 1)
            self.gesendet.append(e.type)
        return n


Struktur = None


def windows(user32):
    """Das echte Modul windows mit dieser Attrappe darunter: Hand.klick ist also der Code, der am PC läuft."""
    global Struktur
    spec = importlib.util.spec_from_file_location("dirigent.windows_maus", WURZEL / "morph" / "desktop" / "windows.py", submodule_search_locations=None)
    w = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[spec.name] = w  # für dataclass
    spec.loader.exec_module(w)
    Struktur = w.MSLLHOOKSTRUCT
    w.user32, w.kernel32, w.H = user32, types.SimpleNamespace(GetModuleHandleW=lambda n: 1, GetCurrentThreadId=threading.get_ident), C.c_void_p
    w.HOOKPROC = C.CFUNCTYPE(C.c_ssize_t, C.c_int, C.c_size_t, C.c_ssize_t)
    w.gedrueckt = lambda name: False
    return w
