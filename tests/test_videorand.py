"""Videomodus ohne Blinzeln, zweiter Anlauf (24.12.2026, 16:15 bis 16:34 auf dem PC des Nutzers: 27 von 74 Bildern blinzelten): Eine leere Fläche zählte als Bild über den ganzen Bildschirm, und während
die Bühne zur Karte umzog, gab er sofort auf. Dazu der feine Rand, solange er läuft, und dass er auf Zuruf auch im Video redet."""
import ast
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.desktop import recording_frame, underneath  # noqa: E402
from morph.overlay import controls  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.desktop.video_mode import IS_MOVING, NoReplacementError  # noqa: E402
from test_videomodus import dirigent  # noqa: E402


class Buehne:
    def __init__(self, *antworten): self.antworten, self.n = list(antworten), 0
    def ask(self, b, time_limit):
        self.n += 1
        return self.antworten.pop(0) if len(self.antworten) > 1 else self.antworten[0]


def wo(*antworten):
    d, uhr = underneath.Underneath(b := Buehne(*antworten), None), [0.0]
    d.clock, d.sleep = lambda: uhr[0], lambda s: uhr.__setitem__(0, uhr[0] + s)
    return d, b, uhr


def test_zieht_sie_gerade_um_wartet_das_bild_kurz_statt_zu_blinzeln():
    """16:21:58: Die Karte kam, die Figur musste dafür vom anderen Bildschirm herüber, und genau dann blinzelte sie."""
    um = {"ok": False, "grund": IS_MOVING}
    d, b, uhr = wo(um, um, um, {"ok": True, "decke": [["figur", 1, 2, 3, 4]]})
    assert d.where(0.3) == [("figur", 1, 2, 3, 4)] and b.n == 4 and uhr[0] < 0.2
    d, b, uhr = wo(um)  # hängt der Umzug, geht es trotzdem weiter, auf die alte Art
    with pytest.raises(NoReplacementError, match=IS_MOVING):
        d.where(0.3)
    assert uhr[0] < 1.5
    for antwort, grund in ((None, "keine Antwort"), ({"ok": False, "grund": "lädt noch"}, "lädt noch")):  # das ändert sich nicht so schnell: sofort, und im Protokoll steht, was es war
        d, b, uhr = wo(antwort)
        with pytest.raises(NoReplacementError, match=grund):
            d.where(0.3)
        assert b.n == 1


# -- Der Rand --------------------------------------------------------------------------------------------------------------------
class User32:
    def __init__(self, nimmt=True): self.nimmt, self.lage, self.aus = nimmt, {}, set()
    def SetWindowDisplayAffinity(self, hwnd, wert):  # noqa: N802
        self.aus.add(hwnd) if wert == 0x11 and self.nimmt else None
        return self.nimmt
    def SetWindowPos(self, hwnd, oben, l, o, b, h, wie): self.lage[hwnd] = (l, o, b, h)  # noqa: N802


def rand(nimmt=True, durch=lambda hwnd: ""):
    u, alle = User32(nimmt), []

    def baue():
        f = N(nr=len(alle) + 1, zu_sehen=False)
        f.winId, f.show, f.hide = lambda: f.nr, lambda: (setattr(f, "zu_sehen", True), u.nimmt and f.nr not in u.aus and pytest.fail("zu sehen, bevor er ausgenommen ist")), lambda: setattr(f, "zu_sehen", False)
        alle.append(f)
        return f
    return recording_frame.RecordingFrame(baue, u, lambda u32, hwnd: durch(hwnd)), u, alle


def test_der_rand_liegt_ganz_aussen_und_geht_mit_auf_den_andern_bildschirm():
    r, u, alle = rand()
    assert r.put_around((-1680, 0, 1680, 1050)) and all(f.zu_sehen for f in alle) and u.aus == {1, 2, 3, 4}
    punkte = [(x, y) for l, o, b, h in u.lage.values() for x in range(l, l + b, 1) for y in range(o, o + h, 1)]
    assert len(punkte) == len(set(punkte)) and (min(x for x, _ in punkte), min(y for _, y in punkte), max(x for x, _ in punkte), max(y for _, y in punkte)) == (-1680, 0, -1, 1049)
    assert len(punkte) == 2 * 2 * (1680 + 1050 - 4)  # zwei Pixel breit, nirgends doppelt
    r.put_around((0, 0, 3440, 1440))
    assert len(alle) == 4 and u.lage[1] == (0, 0, 3440, 2)
    assert not r.put_around(None) and not any(f.zu_sehen for f in alle)
    assert r.put_around((0, 0, 3440, 1440)) and all(f.zu_sehen for f in alle)


def test_lieber_kein_rand_als_einer_im_video_oder_im_weg():
    r, u, alle = rand(nimmt=False)  # sonst stünde er in der Aufnahme und auf Claudes Bild
    assert not r.put_around((0, 0, 800, 600)) and not any(f.zu_sehen for f in alle) and not r.put_around((0, 0, 800, 600))
    sperrt = set()
    r, u, alle = rand(durch=lambda hwnd: "nein" if hwnd in sperrt else "")
    assert r.put_around((0, 0, 800, 600))
    r.check()
    assert r.stands
    sperrt.add(3)  # Qt baute ein Fenster neu, und es nähme jetzt Klicks an: Am Rand liegt das Kreuz jedes grossen Fensters
    r.check()
    assert not r.stands and not any(f.zu_sehen for f in alle)


def test_die_buehne_stellt_ihn_mit_dem_videomodus_und_bei_jedem_umzug():
    quelle = (configuration.ROOT / "morph" / "overlay" / "stage.py").read_text(encoding="utf-8")
    baum = {f.name: ast.get_source_segment(quelle, f) for f in ast.walk(ast.parse(quelle)) if isinstance(f, ast.FunctionDef)}
    assert "rand=place_frame()" in baum["curtain"] and "place_frame()" in baum["put"] and "recording_frame.check()" in baum["mouse"] and "if visibility.video else None" in baum["place_frame"]
    assert controls.keep_click_through  # derselbe Wächter wie bei der Bühne


# -- Reden im Video --------------------------------------------------------------------------------------------------------------
def test_er_darf_auch_im_video_reden_und_bleibt_dabei(tmp_path, monkeypatch):
    from morph.common import settings_catalog
    from morph.tasks.everyday import Everyday
    d = dirigent(tmp_path, monkeypatch)
    d.run_fixed(understanding.understand("Videomodus an", lambda n: False))
    d.voice.muted = True  # nach dem Satz dazu
    a = object.__new__(Everyday)
    a.morph = d
    a.switch_voice(True)  # "Du darfst ruhig reden"
    assert d.voice.muted is False and configuration.read(tmp_path).values["buehne"]["video_stumm"] is False
    d.video_mode(False)
    d.video_mode(True)
    assert d.voice.muted is False
    e = settings_catalog.SETTINGS_BY_ID["buehne.video_stumm"]
    assert not e.is_advanced and any(x.id == e.id for x in settings_catalog.without_sentence())  # nicht unter "mehr" versteckt, und Claude kann es in jeder Fassung selbst umstellen
