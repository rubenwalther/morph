"""Eine Farbe für alles, was vom Fenster der App zu sehen sein kann, und was mit ihm geschah, während der Nutzer es zog.

Ein Fenster besteht aus fünf Ebenen, und jede kann einen Augenblick allein dastehen: beim ersten Zeigen, beim Vergrössern, auf einem Bildschirm mit anderer Skalierung, beim Neuladen.
Hat jede ihre eigene Farbe, blitzt es dann schwarz oder weiss. Darum haben alle denselben Grund, in Dunkel und in Hell (die Tafel "Von Hand" ist in der App dunkel):
  Seite          html und body, --grund in web/buehne.css; der Ton steht schon in der Adresse (web/app/anfang.js), also stimmt er vom ersten Bild an
  Webansicht     QWebEnginePage.setBackgroundColor, bis die Seite da ist und wo sie noch nicht gezeichnet hat
  Qt-Fenster     die Palette (Window). Kein Stylesheet: Das malte bei einer eigenen Klasse nicht sicher, und die Dialoge davor erbten es
  Fensterklasse  ihr Pinsel, und was Windows löschen lässt (WM_ERASEBKGND), bevor Qt das erste Bild fertig hat
  Rahmen         Titelleiste von Windows 11, dazu dunkel oder hell für die Zeichen darauf; Windows 10 kennt nur das Zweite
Was hier nicht zu erreichen ist: Wird das Fenster grösser, zeigt Windows im neuen Streifen, bis Qt gezeichnet hat, die Farbe der Zeichenfläche von Direct3D (Schwarz). Qt gibt sie nicht her.

appfenster.py ruft es; für die Prüfungen am Schreibtisch kommen user32, dwmapi und gdi32 von aussen. UNTER WINDOWS NOCH NIE GELAUFEN."""
from __future__ import annotations

import ctypes as C
import time

GRUND = {"dunkel": "#1f1f1f", "hell": "#ffffff"}  # wie --grund in web/buehne.css (test_fensterfarbe.py)
TINTE = {"dunkel": "#efefef", "hell": "#1a1a1a"}

WM_GROESSE, WM_LOESCHEN, WM_EINSTELLUNG, WM_THEMA = 0x0005, 0x0014, 0x001A, 0x031A
WM_ZIEHT, WM_LOSGELASSEN, WM_SKALA = 0x0231, 0x0232, 0x02E0  # WM_ENTERSIZEMOVE, WM_EXITSIZEMOVE, WM_DPICHANGED


def ton(aussehen) -> str:
    """Aus [buehne] aussehen: "hell" oder "dunkel"."""
    return "hell" if aussehen == "hell" else "dunkel"


def farbwert(farbe: str) -> int:
    """"#rrggbb" als COLORREF (0x00bbggrr)."""
    r, g, b = (int(farbe[i:i + 2], 16) for i in (1, 3, 5))
    return b << 16 | g << 8 | r


class _Kasten(C.Structure):  # RECT
    _fields_ = [(n, C.c_long) for n in ("left", "top", "right", "bottom")]


class Rahmen:
    """Die zwei Ebenen, die Windows gehören: Fensterklasse und Titelleiste. Kann diese Fassung von Windows etwas davon nicht, bleibt es, wie es war."""

    def __init__(self, user32, dwmapi, gdi32):
        self.user32, self.dwmapi, self.gdi32 = user32, dwmapi, gdi32
        self._pinsel: dict[int, int] = {}  # je Farbe einer, zwei im Ganzen: Die Fensterklasse behält ihn, also bleibt er bis zum Ende
        H, Z = C.c_void_p, C.c_int
        for lib, name, res, args in ((gdi32, "CreateSolidBrush", H, [C.c_uint]), (user32, "FillRect", Z, [H, H, H]), (user32, "GetClientRect", Z, [H, H]), (user32, "SetClassLongPtrW", H, [H, Z, H]),
                                     (dwmapi, "DwmSetWindowAttribute", C.c_long, [H, C.c_uint, H, C.c_uint]), (user32, "IsWindowArranged", Z, [H])):
            try:
                f = getattr(lib, name)
                f.restype, f.argtypes = res, args
            except AttributeError:  # diese Fassung von Windows kennt es nicht
                pass

    def pinsel(self, ton_: str) -> int:
        farbe = farbwert(GRUND[ton_])
        if farbe not in self._pinsel:
            self._pinsel[farbe] = self.gdi32.CreateSolidBrush(farbe)
        return self._pinsel[farbe]

    def stelle(self, hwnd: int, ton_: str) -> None:
        for nr, wert in ((20, int(ton_ == "dunkel")), (35, farbwert(GRUND[ton_]))):  # DWMWA_USE_IMMERSIVE_DARK_MODE, DWMWA_CAPTION_COLOR (ab Windows 11)
            self.dwmapi.DwmSetWindowAttribute(hwnd, nr, C.byref(C.c_int(wert)), 4)
        self.user32.SetClassLongPtrW(hwnd, -10, self.pinsel(ton_))  # GCLP_HBRBACKGROUND

    def fuelle(self, hwnd: int, leinwand: int, ton_: str) -> bool:
        """Windows will den Grund gelöscht haben. Qt täte nichts, und bis zu seinem ersten Bild stünde dort, was gerade im Speicher lag."""
        r = _Kasten()
        return bool(leinwand and self.user32.GetClientRect(hwnd, C.byref(r)) and self.user32.FillRect(leinwand, C.byref(r), self.pinsel(ton_)))

    def angedockt(self, hwnd: int) -> bool:
        """Hat er es an den Rand oder in ein Raster von Windows 11 gelegt? Dann verstellt niemand seine Grösse."""
        try:
            return bool(self.user32.IsWindowArranged(hwnd))
        except (AttributeError, OSError):
            return False


def rahmen():
    """Der von diesem PC; None, wo es kein Windows gibt."""
    import sys
    if sys.platform != "win32":
        return None
    from . import windows as w
    return Rahmen(w.user32, w.dwmapi, C.WinDLL("gdi32"))


class Umschlaege:
    """Was dem Fenster beim Ziehen geschah: andere Skalierung, andere Grösse. Blitzt es am PC, steht im Protokoll, was im selben Augenblick umschlug. Nur Kennwörter und Zahlen.
    melde(was, zahlen): "gezogen" nach jedem Ziehen; "skala", wenn sie sonst wechselte (Windows umgestellt, Bildschirm angesteckt); "neu", wenn Qt das Fenster neu anlegte (appfenster.py). wo(): woran man den Bildschirm erkennt, auf dem es liegt."""
    HOECHSTENS = 6  # so viele Wechsel der Skalierung stehen einzeln da

    def __init__(self, melde, wo=lambda: None, uhr=time.monotonic):
        self.melde, self.wo, self.uhr = melde, wo, uhr
        self.zieht = False
        self._skala = 0  # Prozent, zuletzt gesehen
        self._ab, self._groessen, self._masse, self._wechsel, self._von = 0.0, 0, None, [], None

    def _leere(self) -> None:
        self._ab, self._groessen, self._masse, self._wechsel, self._von = self.uhr(), 0, None, [], self.wo()

    def beginnt_mit(self, prozent: int) -> None:
        """Die Skalierung, mit der das Fenster aufging: Sonst weiss der erste Wechsel nicht, woher er kam."""
        self._skala = self._skala or prozent

    def nimm(self, nachricht: int, wparam: int, lparam: int) -> None:
        if nachricht == WM_ZIEHT:
            self._leere()
            self.zieht = True
        elif nachricht == WM_SKALA:
            neu, alt = round((wparam & 0xFFFF) / 96 * 100), self._skala
            self._skala = neu
            if self.zieht:
                self._wechsel.append([alt, neu])
            elif alt != neu:
                self.melde("skala", {"von": alt, "nach": neu})
        elif nachricht == WM_GROESSE and self.zieht:
            self._groessen, self._masse = self._groessen + (lparam != self._masse), lparam
        elif nachricht == WM_LOSGELASSEN and self.zieht:
            self.zieht = False
            aus = {"ms": round((self.uhr() - self._ab) * 1000), "groesse": self._groessen, "skala": len(self._wechsel), "schirm": self.wo() != self._von}
            if self._wechsel:
                aus["wechsel"] = self._wechsel[:self.HOECHSTENS]
            self.melde("gezogen", aus)
