"""Zwischen dem letzten Blick und der Hand: Was dann noch geschieht, hält ihn auch dann auf. Jeder Fall ist nachgestellt, wie er unter Windows entsteht: Eine Frage oder ein Foto dauert, und inzwischen ändert sich etwas."""
import threading
from types import SimpleNamespace as N

import numpy as np
import pytest

import spielwelt as sw
from morph.reflex import reflexes as R
from morph.safety.gatekeeper import Target
from morph.reflex.reflex_language import Program


class Feldwelt(sw.Welt):
    """Ein graues Brett mit einem Muster, das verrutschen kann; ein Klick darauf ändert es."""
    titel_, X, Y, MUSTER = "Spiel - Google Chrome", 200, 150, np.random.default_rng(4).integers(0, 2, (10, 10))

    def __init__(self):
        super().__init__()
        self.weg, self.clicks, self.gezogen, self.n = 0, [], [], 0

    def clicked(self, x, y):
        self.clicks.append((x, y))
        self.n += self._drin(x, y)

    def _drin(self, x, y): return self.X + self.weg <= x < self.X + self.weg + 300 and self.Y <= y < self.Y + 300

    def drag(self, x0, y0, x1, y1): self.gezogen.append((x0 - self.f[0], y0 - self.f[1], x1 - self.f[0], y1 - self.f[1]))

    def bild(self):
        b = np.full((700, 1000, 3), 240, np.uint8)
        x = self.X + self.weg
        b[self.Y:self.Y + 300, x:x + 300] = np.kron(self.MUSTER, np.ones((30, 30), int))[..., None] * 120 + 60
        b[self.Y + 120:self.Y + 180, x + 120:x + 180] = (200, 40, 40)
        b[self.Y + 200:self.Y + 280, x + 10:x + 90] = (40, 40 + 90 * (self.n % 3), 200)  # hier sieht man, dass der Klick wirkte
        return b


def lauf(w, quelle, stopp=lambda: False, felder=None, sekunden=4.0, **mehr):
    felder = felder or {"feld": R.Field("feld", "stelle", 200, 150, 300, 300)}
    return R.Run(w, w.window(7), felder, Program(quelle, R.ABILITIES, felder), w.rules, stopp, at_most_s=sekunden, **mehr)


@pytest.mark.parametrize("was", ["passwort", "stopp", "maus", "esc", "anderes_fenster"])
def test_nach_der_nachfrage_wegen_eines_knopfs_gilt_die_letzte_antwort_und_jeder_grund_anzuhalten(was):
    """Er weiss, wie Ziele aussehen, und dort meldet Windows einen Knopf: Er fragt nach. Kommt in dieser Zeit etwas dazwischen, klickt er nicht."""
    w, an = Feldwelt(), []
    einer = lauf(w, "klick(350, 300)", lambda: bool(an) and was == "stopp")
    einer.effect.hits, einer._last_blobs = R.KNOWS_TARGETS, [(350, 300, (200, 40, 40), 60.0)]
    antworten = iter([Target(w.prozess_, w.titel_, "Weiter", "button")])

    def lage_bei(x, y):
        if (erste := next(antworten, None)) is not None:
            return erste
        an.append(1)
        w.maus_weg, w.esc_ = was == "maus", was == "esc"
        if was == "anderes_fenster":
            w.window_at = lambda x, y: 8
        return Target(w.prozess_, w.titel_, "Passwort", "edit", password=True) if was == "passwort" else Target(w.prozess_, w.titel_, "", "document")
    w.target_at = lage_bei
    v = einer.execute()
    assert an and not w.clicks and v.ending == {"passwort": "gesperrt", "anderes_fenster": "fenster"}.get(was, was)


@pytest.mark.parametrize("was", ["nichts", "stopp", "maus", "esc"])
def test_was_waehrend_des_letzten_fotos_kommt_haelt_auch_den_schnellen_klick_auf(was):
    w, an = Feldwelt(), []
    einer = lauf(w, "klick(350, 300)\nklick(350, 300)", lambda: bool(an) and was == "stopp")
    foto, frisch = w.photo, einer._smooth_spot

    def fleck(x, y):
        if len(w.clicks) == 1:  # der zweite geht ohne neue Frage an Windows: Vor ihm braucht er noch ein Bild, und dabei geschieht es
            einer._image = None

            def knips(*wo):
                an.append(1)
                w.maus_weg, w.esc_ = was == "maus", was == "esc"
                w.sleep(0.05)
                return foto(*wo)
            w.photo = knips
        return frisch(x, y)
    einer._smooth_spot = fleck
    v = einer.execute()
    assert an and ((len(w.clicks), v.ending) == (1, was) if was != "nichts" else len(w.clicks) == 2 and einer._quick)


def test_ein_neuer_gesperrter_titel_haelt_jeden_faden_auf_auch_wenn_ihn_ein_anderer_zuerst_sah():
    """Der Wachfaden sieht den neuen Titel und fragt noch, was das für ein Fenster ist. In dieser Lücke darf der andere nicht weiterspielen."""
    w = Feldwelt()
    einer = lauf(w, "klick(350, 300)")
    einer.began = w.clock()
    einer.look_there()
    w.titel_, prozess, sah = "Anmelden - Bank - KeePassXC", w.process, []
    w.prozess_ = "keepassxc.exe"

    def haupt():
        try:
            einer.look_there()
            einer.halt()
            sah.append("weiter")
        except R.HaltError as e:
            sah.append(e.reason)
    faden = threading.Thread(target=haupt, daemon=True)

    def fragt(hwnd):
        if threading.current_thread() is not faden and not faden.is_alive() and not sah:
            faden.start()
            faden.join(0.3)
        return prozess(hwnd)
    w.process = fragt
    einer.look_there()
    faden.join(2)
    assert sah == ["gesperrt"] and einer.halted is not None and einer.halted.reason == "gesperrt"


def test_wechselt_der_titel_waehrend_er_nach_dem_cursor_fragt_fragt_er_nochmals():
    """Dasselbe Fenster, eine neue Seite: Die Antwort von eben galt noch der alten."""
    w = Feldwelt()
    fragen = iter([Target(w.prozess_, w.titel_, "", "document")])

    def lage_fokus():
        if (erste := next(fragen, None)) is not None:
            w.titel_ = "Anmelden - Google Chrome"
            return erste
        return Target(w.prozess_, w.titel_, "Passwort", "edit", password=True)
    w.target_in_focus = lage_fokus
    v = lauf(w, 'taste("a")').execute()
    assert v.ending == "gesperrt" and not [g for g in w.done if g[0] == "runter"]


def test_der_faden_der_nebenher_fragt_sieht_nie_eine_halbfertige_flaeche():
    w = Feldwelt()
    einer = lauf(w, "klick(350, 300)")
    gesehen = []

    class Merkt(dict):
        def __setitem__(self, k, v):
            gesehen.append(set(v))
            super().__setitem__(k, v)

        def setdefault(self, k, v=None):
            gesehen.append(set(v))
            return super().setdefault(k, v)
    einer._surfaces = Merkt()
    einer.execute()
    assert w.clicks and gesehen and all({"seit", "ort", "seite", "dauert", "farben"} <= g for g in gesehen)


@pytest.mark.parametrize("griff", ["klick", "ziehe"])
def test_verrutscht_das_feld_vor_dem_handgriff_gilt_der_neue_ort(griff):
    """Er merkt es erst unmittelbar vor der Hand (die letzten Griffe wirkten nicht): Der Ort, den er dann nimmt, ist der im verschobenen Feld."""
    w = Feldwelt()
    einer = lauf(w, 'klick("feld")' if griff == "klick" else 'ziehe("feld", (250, 400))')
    vor = einer._before_grip

    def vor_der_hand(art=""):
        vor(art)
        if not w.weg:
            w.weg = 350
            einer.fields = {"feld": R.Field("feld", "stelle", 550, 150, 300, 300)}
            einer.ux, einer._image = einer.ux - 350, None
            einer.has_moved = True
            einer._moved_times = getattr(einer, "_moved_times", 0) + 1
    einer._before_grip = vor_der_hand
    v = einer.execute()
    if griff == "klick":
        assert w.clicks == [(700, 300)], v
    else:
        assert w.gezogen == [(700, 300, 600, 400)], v


def test_ein_ziel_aus_dem_bild_von_vor_dem_verrutschen_klickt_er_nicht():
    w = Feldwelt()
    einer = lauf(w, 'f = flecken("feld", (200, 40, 40))\nklick(f[0])')
    vor = einer._before_grip

    def vor_der_hand(art=""):
        vor(art)
        if not w.weg:
            w.weg = 350
            einer.fields = {"feld": R.Field("feld", "stelle", 550, 150, 300, 300)}
            einer.ux, einer._image = einer.ux - 350, None
            einer._moved_times = getattr(einer, "_moved_times", 0) + 1
    einer._before_grip = vor_der_hand
    einer.execute()
    assert not w.clicks


def test_was_waehrend_des_wartens_am_ende_des_ziehens_aufgeht_haelt_ihn_an():
    w = Feldwelt()
    einer = lauf(w, 'ziehe("feld", (250, 400))')
    vor = einer._before_grip

    def vor_der_hand(kind=""):
        vor(kind)
        w.target_at = lambda x, y: Target(w.prozess_, w.titel_, "Passwort", "edit", password=True) if x - w.f[0] == 250 else Target(w.prozess_, w.titel_, "", "document")
    einer._before_grip = vor_der_hand
    v = einer.execute()
    assert v.ending == "gesperrt" and not w.gezogen


class Escwelt(Feldwelt):
    """Windows sagt für Escape nur, ob die Taste unten ist, nicht von wem."""
    nutzer = staticmethod(lambda jetzt: False)

    def esc(self): return "esc" in self.held_keys or self.nutzer(self.clock())


def test_tippt_der_nutzer_kurz_nach_dem_eigenen_escape_auf_escape_haelt_er_an():
    w = Escwelt()
    seit = []

    def nutzer(jetzt):
        hoch = next((t for art, k, t in w.done if art == "hoch" and k == "esc"), None)
        an = hoch is not None and hoch + 0.12 <= jetzt <= hoch + 0.20
        if an:
            seit.append(jetzt)
        return an
    w.nutzer = nutzer
    v = lauf(w, 'taste("esc")\nfor i in range(200):\n    warte(0.01)').execute()
    assert seit and v.ending == "esc" and v.seconds < 0.5


def test_das_eigene_escape_haelt_ihn_nicht_an_und_lange_halten_darf_er_es_nicht():
    """Escape ist auch die Bremse des Nutzers: Hielte er es selbst, hörte er sie nicht."""
    w = Escwelt()
    v = lauf(w, 'taste("esc")\nwarte(0.3)\ntaste("a")').execute()
    assert v.ending == "fertig" and [k for art, k, _ in w.done if art == "runter"] == ["esc", "a"]
    for quelle in ('halte("esc", 1)', 'unten("esc")', 'tasten(["esc"])'):
        w = Escwelt()
        v = lauf(w, quelle).execute()
        assert v.ending == "fehler" and "Escape" in v.text and not w.done
