"""des Nutzers erster Versuch mit WebGrid (24.12.2026, 17:45): "0 von 0, und er sagte die ganze Zeit, ich benutze die Maus. Ich benutze sie nicht." Der schnelle Klick setzt den Zeiger, und bis er sich
die neue Stelle gemerkt hat, sieht der wachende Faden des Reflexes sie schon: Der hielt sie für die Hand des Nutzers. Unter Windows dauert dieser Augenblick, weil jede Bewegung zuerst durch die eigenen
Mausmelder geht (bedienung.py)."""
import threading
import time
from types import SimpleNamespace as N

import pytest
from dirigent import windows as w


class Zeiger:
    """user32 mit einem Zeiger, der nach SetCursorPos schon drüben steht, während der Aufruf noch läuft."""
    def __init__(self, dauert=0.004):
        self.ort, self.dauert, self.tick = (100, 100), dauert, 1000

    def GetCursorPos(self, p):
        p._obj.x, p._obj.y = self.ort
        return 1

    def SetCursorPos(self, x, y):
        self.ort = (x, y)
        time.sleep(self.dauert)
        return 1

    def GetSystemMetrics(self, i): return {76: -1680, 77: 0, 78: 5120, 79: 1440}[i]
    def GetAsyncKeyState(self, vk): return 0


@pytest.fixture
def hand(monkeypatch):
    u = Zeiger()
    monkeypatch.setattr(w, "user32", u, raising=False)
    monkeypatch.setattr(w, "letzte_eingabe", lambda: u.tick)
    monkeypatch.setattr(w, "_eigene_eingabe", None)
    gesendet = []

    def sende(liste):
        gesendet.append(len(liste))
        u.tick += 5
        w._eigene_eingabe = u.tick
    monkeypatch.setattr(w, "_sende", sende)
    h = w.Hand("rctrl", "pause", sprechtaste=lambda: False)
    return N(h=h, u=u, gesendet=gesendet)


def lauf(hand, klicks=25, stoeren=lambda i: None):
    """Wie ein Reflex: Ein Faden klickt über das ganze Raster, ein anderer fragt jede halbe Millisekunde, ob der Nutzer die Maus nahm."""
    genommen, ende = [], threading.Event()

    def wache():
        while not ende.is_set():
            hand.h.blick()
            if hand.h.uebernommen():
                genommen.append(hand.u.ort)
                return
            time.sleep(0.0005)
    f = threading.Thread(target=wache)
    hand.h.maus_merken()
    f.start()
    try:
        for i in range(klicks):
            stoeren(i)
            hand.h.klick_flink(300 + (i * 337) % 900, 200 + (i * 211) % 700)
            time.sleep(0.002)
    except OSError:
        pass
    finally:
        ende.set()
        f.join(2)
    return genommen


def test_seine_eigenen_schnellen_klicks_sind_nie_nutzers_hand(hand):
    assert lauf(hand) == [] and len(hand.gesendet) == 25


def test_greift_nutzer_wirklich_zu_haelt_er_sofort(hand):
    def stoeren(i):
        if i == 10:
            hand.u.tick += 500  # eine echte Eingabe
            hand.u.ort = (hand.u.ort[0] + 400, hand.u.ort[1] + 150)
    lauf(hand, stoeren=stoeren)
    assert len(hand.gesendet) == 10 and hand.h._genommen


@pytest.mark.parametrize("weit", [3, 20, 60])
def test_ein_stoss_an_den_tisch_beendet_den_lauf_nicht(hand, weit):
    def stoeren(i):
        if i == 10:
            hand.u.tick += 500
            hand.u.ort = (hand.u.ort[0] + weit, hand.u.ort[1])
    genommen = lauf(hand, stoeren=stoeren)
    assert genommen == []


@pytest.mark.parametrize("daneben", [0, 5, 1])  # nie, jedes fünfte Mal zuerst, immer
def test_auch_wenn_setcursorpos_als_eingabe_zaehlt_und_zuerst_daneben_landet(hand, daneben):
    """Zwischen Bildschirmen mit verschiedener Skalierung stimmt oft erst das zweite Mal. Danach hielt er die falsche Stelle für die Hand des Nutzers, 958 Pixel weit."""
    u, n, setze = hand.u, [], hand.u.SetCursorPos

    def wackelig(x, y):
        n.append(1)
        u.tick += 700  # Windows sieht eine Eingabe, lange nach seiner letzten eigenen
        return setze(*((x // 2, y // 2) if daneben and len(n) % daneben == 0 else (x, y)))
    u.SetCursorPos = wackelig
    hand.h.klick = lambda x, y, art: hand.gesendet.append(2)  # der gewöhnliche, langsame Weg
    assert lauf(hand, klicks=20) == [] and len(hand.gesendet) == 20


def test_solange_sendinput_noch_laeuft_ist_die_eingabe_seine_eigene(monkeypatch):
    """Die eigenen Mausmelder halten SendInput auf, Windows zählt die Eingabe schon, und die Tastenschleife sieht gerade dann nach."""
    u = Zeiger(0)
    monkeypatch.setattr(w, "user32", u, raising=False)
    monkeypatch.setattr(w, "letzte_eingabe", lambda: u.tick)
    monkeypatch.setattr(w, "_eigene_eingabe", 1000)
    h = w.Hand("rctrl", "pause", sprechtaste=lambda: False)

    def sendet(n, feld, groesse):
        u.tick += 500
        for _ in range(3):
            h.blick()
        return n
    u.SendInput = sendet
    h.blick()
    w._sende([w._maus(0x0002)])
    h.blick()
    assert h.benutzt_vor() > 1e6 and h.tat_vor() > 1e6 and w._sendet == 0
    u.tick += 500  # das war er wirklich
    assert h.benutzt_vor() < 1


def test_eine_hand_die_nur_auf_der_maus_liegt_haelt_nichts_auf(hand):
    def stoeren(i):
        hand.u.tick += 500
        hand.u.ort = (hand.u.ort[0] + (-1) ** i * 3, hand.u.ort[1] + 2)
    assert lauf(hand, stoeren=stoeren) == [] and len(hand.gesendet) == 25
