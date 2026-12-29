"""Tippen in der klassischen Konsole (conhost.exe). "Prüf dich" meldete es am 23.12.2026 zweimal rot: Der Befehl kam nicht an, "ein Zeichen nein, eine Taste ja". Im Windows Terminal ging es."""
import pytest

from morph.desktop import windows
from tastatur import Tastatur

BEFEHLE = ["Get-Date", "git --version", 'Get-ChildItem "D:\\Fotos\\Zoë" | Where-Object { $_.Length -gt 5MB }', "ls ~/Downloads/*.pdf", "$a = @(1..5); $a[0] ^ 3 `", "echo 'Grüsse für Müller, 5 %' > a_b.txt && dir", "[math]::Round(3.5) # ~n ^e `e ´a €", "a\tb\nc"]


class Win(Tastatur):
    """user32, so weit das Tippen es braucht."""
    def __init__(self, klasse):
        self.klasse_vorn, self.da, self.gesendet, self.items = klasse, "", 0, 0

    def klasse(self, hwnd): return self.klasse_vorn if hwnd == 88 else ""
    def GetForegroundWindow(self): return 88
    def zeichen_an(self, hwnd, z): self.da += z

    def SendInput(self, n, feld, groesse):
        self.gesendet += 1
        for e in feld:
            self.taste_an(88, e.u.ki)
        return n

    def PostMessageW(self, hwnd, was, wert, l):
        self.items += 1
        self.nachricht_an(hwnd, was, wert)
        return 1


@pytest.fixture
def hand(monkeypatch):
    def bau(klasse="ConsoleWindowClass"):
        w = Win(klasse)
        monkeypatch.setattr(windows, "user32", w, raising=False)
        return w, windows.Hand("rshift", "pause", talk_key=lambda: False)
    return bau


@pytest.mark.parametrize("text", BEFEHLE)
@pytest.mark.parametrize("klasse", ["ConsoleWindowClass", "CASCADIA_HOSTING_WINDOW_CLASS"])
def test_jeder_befehl_kommt_genau_so_an(hand, klasse, text):
    w, h = hand(klasse)
    h.type_text(text, lambda: None)
    assert w.da == text and not w._gehalten and not w._tot


def test_in_der_konsole_mit_tasten_sonst_wie_bisher(hand):
    w, h = hand()
    h.type_text("Get-Date", lambda: None)
    assert w.gesendet and not w.items
    assert not windows.is_classic_console(None) and windows.is_classic_console(88)


@pytest.mark.parametrize("text", ["echo → fertig", "echo Привет", "echo 😀", "Grüsse ñ"])
def test_was_es_auf_der_tastatur_nicht_gibt_geht_als_fertiges_zeichen(hand, text):
    """Der ganze Text auf demselben Weg: Nachrichten überholen Tasten, gemischt käme er durcheinander an."""
    w, h = hand()
    h.type_text(text, lambda: None)
    assert w.items and not w.gesendet and w.da.encode("utf-16", "surrogatepass").decode("utf-16") == text


def test_mit_feststelltaste_kommt_es_nicht_verkehrt_an(hand):
    w, h = hand()
    w.fest = True
    h.type_text("Get-Date", lambda: None)
    assert w.da == "Get-Date"


def test_stopp_mitten_im_tippen_laesst_keine_umschalttaste_unten(hand):
    w, h = hand()
    mal = []

    def halt():
        mal.append(1)
        if len(mal) > 2:
            raise RuntimeError("Notstopp")
    with pytest.raises(RuntimeError):
        h.type_text("ABCDEFGHIJKLMNOPQRSTUVWXYZ" * 3, halt)
    assert 0 < len(w.da) < 40 and not w._gehalten


def test_nimmt_windows_es_nicht_an_sagt_er_es(hand, monkeypatch):
    w, h = hand()
    w.PostMessageW = lambda *a: 0
    with pytest.raises(OSError, match="nicht angenommen"):
        h.type_text("→", lambda: None)
