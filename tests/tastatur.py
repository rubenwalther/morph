"""Eine Schweizer Tastatur, wie Windows sie kennt (für Attrappen von user32): welche Taste ein Zeichen macht, und welches Zeichen eine Taste macht, samt toten Tasten. Und das klassische
Konsolenfenster, wie es sich am 23.12.2026 auf dem PC des Nutzers zeigte: Zeichen ohne Taste verschwinden darin, echte Tasten und fertige Zeichen (WM_CHAR) kommen an."""
import string

TOT = "^`~´¨"  # warten auf das nächste Zeichen
STUFEN = {0: 0, 1: 1, 6: 2}  # ohne, Umschalt, AltGr (Strg und Alt)
_REIHEN = {0xBF: "§°", 0x31: "1+¦", 0x32: '2"@', 0x33: "3*#", 0x34: "4ç", 0x35: "5%", 0x36: "6&¬", 0x37: "7/|", 0x38: "8(¢", 0x39: "9)", 0x30: "0=", 0xDB: "'?´", 0xDD: "^`~", 0xBA: "üè[", 0xC0: "¨!]", 0xDE: "öé", 0xDC: "äà{",
           0xDF: "$£}", 0xE2: "<>\\", 0xBC: ",;", 0xBE: ".:", 0xBD: "-_", 0x20: "  ", **{ord(b): b.lower() + b + ("€" if b == "E" else "") for b in string.ascii_uppercase}}
TASTEN = {z: (vk, [0, 1, 6][n]) for vk, reihe in _REIHEN.items() for n, z in reversed(list(enumerate(reihe)))}


class Tastatur:
    """Für user32: self.klasse(hwnd) sagt, was für ein Fenster es ist; self.zeichen_an(hwnd, zeichen) nimmt entgegen, was dort ankommt."""
    fest = False  # die Feststelltaste
    _tot, _gehalten = "", frozenset()

    def GetClassNameW(self, hwnd, puffer, n): puffer.value = self.klasse(hwnd); return len(puffer.value)
    def GetWindowThreadProcessId(self, hwnd, pid): return 0 if self.klasse(hwnd) == "ConsoleWindowClass" else 9
    def GetKeyboardLayout(self, faden): return 0x08070807 if faden == 0 else 0  # für den Faden einer Konsole nennt Windows keine
    def GetKeyState(self, vk): return 1 if vk == 20 and self.fest else 0
    def MapVirtualKeyW(self, key, kind): return 0  # only asked for on Windows

    def VkKeyScanExW(self, z, layout):
        assert layout == 0x08070807 and len(z) == 1
        if z not in TASTEN:
            return -1
        vk, stufe = TASTEN[z]
        return stufe << 8 | vk

    def ToUnicodeEx(self, vk, scan, unten, puffer, n, wie, layout):
        assert wie & 4, "das stellte die Tastatur des Nutzers um"
        z = self.macht(vk, {c for c in (16, 17, 18) if unten[c] & 0x80})
        puffer.value = z
        return -1 if z and z in TOT else len(z)

    def macht(self, vk, gehalten) -> str:
        stufe = STUFEN.get(sum(b for c, b in ((16, 1), (17, 2), (18, 4)) if c in gehalten))
        reihe = _REIHEN.get(vk, "")
        z = reihe[stufe] if stufe is not None and stufe < len(reihe) else ""
        return z.swapcase() if self.fest and z.isalpha() else z

    def taste_an(self, hwnd, k) -> None:
        """Ein Tastenereignis (KEYBDINPUT), wie das Fenster vorn es sieht."""
        hoch = bool(k.dwFlags & 2)
        if k.dwFlags & 4:  # ein Zeichen ohne Taste
            if not hoch and self.klasse(hwnd) != "ConsoleWindowClass":
                self.zeichen_an(hwnd, bytes((k.wScan & 255, k.wScan >> 8)).decode("utf-16-le", "replace"))
            return
        if k.wVk in (16, 17, 18):
            self._gehalten = self._gehalten - {k.wVk} if hoch else self._gehalten | {k.wVk}
        elif not hoch and k.wVk in (13, 9):
            self.zeichen_an(hwnd, "\n" if k.wVk == 13 else "\t")
        elif not hoch and (z := self.macht(k.wVk, self._gehalten)):
            if self._tot:  # mit der Leertaste schreibt sie sich selbst, sonst verschmilzt sie oder steht davor
                z, self._tot = self._tot if z == " " else {"^e": "ê", "`e": "è", "´e": "é", "~n": "ñ", "^a": "â"}.get(self._tot + z, self._tot + z), ""
            elif z in TOT:
                self._tot = z
                return
            self.zeichen_an(hwnd, z)

    def nachricht_an(self, hwnd, was, wert) -> None:
        if was == 0x0102:
            self.zeichen_an(hwnd, "\n" if wert == 13 else chr(wert))
