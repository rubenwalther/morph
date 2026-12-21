""""Markierung, mit welchem er gerade arbeitet, also hervorgehoben bei der App." Während eines Auftrags
zeigt die Bühne einen dünnen Rahmen um das Fenster der letzten Aktion, in echten Pixeln; nach dem Auftrag ist er weg."""
import sys
import threading
from pathlib import Path
from types import SimpleNamespace as N

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import buehne, konfig  # noqa: E402
from dirigent.hirn import Ergebnis  # noqa: E402
from dirigent.pfoertner import Lage  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import Werkzeuge  # noqa: E402

K = konfig.lies()


class Haende(at.Haende):
    """Zwei Fenster: Chrome links (x < 1280), Editor rechts. Vorn ist der Editor."""
    def __init__(self):
        super().__init__()
        self.gefragt = []
        self.vorn_rahmen = (2, 1280, 0, 2560, 1392)
    def arbeitsfenster(self, punkt=None):
        self.gefragt.append(punkt)
        if punkt is None:
            return self.vorn_rahmen
        return (1, 0, 0, 1280, 1392) if punkt[0] < 1280 else (2, 1280, 0, 2560, 1392)


def bau():
    w = Werkzeuge(Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), K.regeln, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    return w


def rahmen(w):
    return [p for p in w.buehne.post if p.get("art") == "arbeit"]


def klick(w, x_schirm, y_schirm=500):
    bx, by = w.abbild.zum_bild(x_schirm, y_schirm)
    return w.runde([at.ruf("left_click", True, coordinate=[bx, by])])


def test_rahmen_um_das_fenster_des_klicks_in_echten_pixeln():
    w = bau()
    klick(w, 300)
    assert rahmen(w) == [{"art": "arbeit", "an": True, "links": 0, "oben": 0, "rechts": 1280, "unten": 1392,
                          "schild": "Dirigent arbeitet hier"}]  # das Schild in der Sprache des Dirigenten (texte.py)
    x, y = w.haende.gefragt[-1]
    assert abs(x - 300) <= 2 and abs(y - 500) <= 2  # der echte Punkt des Klicks, nicht der im Bild


def test_gleiches_fenster_nichts_neues_anderes_fenster_wandert():
    w = bau()
    klick(w, 300)
    klick(w, 500)
    assert len(rahmen(w)) == 1
    klick(w, 2000)
    assert len(rahmen(w)) == 2 and rahmen(w)[-1]["links"] == 1280


def test_tastatur_meint_das_vordere_fenster():
    w = bau()
    w.runde([at.ruf("type", True, text="Hallo")])
    assert w.haende.gefragt == [None] and rahmen(w)[-1]["links"] == 1280


def test_zeigen_zeichnen_warten_bewegen_den_rahmen_nicht():
    w = bau()
    w.runde([at.ruf("zeige", x=10, y=10, text="Hier"), at.ruf("zeichne", formen=[{"form": "kreis", "x": 1, "y": 1, "x2": 9, "y2": 9}])])
    w.runde([at.ruf("wait", True, duration=0), at.ruf("screenshot", True), at.ruf("cursor_position", True)])
    assert rahmen(w) == [] and w.haende.gefragt == []


def test_gesperrte_aktion_zeigt_keinen_rahmen():
    w = bau()
    w.haende.fokus = Lage("chrome.exe", "Login", "Passwort", "edit", True)
    assert w.runde([at.ruf("type", True, text="geheim")])[0]["is_error"]
    assert rahmen(w) == []


def test_kein_fenster_gefunden_rahmen_bleibt():
    w = bau()
    klick(w, 300)
    w.haende.arbeitsfenster = lambda punkt=None: None  # eigenes oder gesperrtes Fenster, Desktop
    klick(w, 2000)
    assert len(rahmen(w)) == 1


def test_fehler_beim_fragen_bricht_nichts():
    w = bau()
    w.haende.arbeitsfenster = lambda punkt=None: (_ for _ in ()).throw(OSError("Windows sagt nichts"))
    e = klick(w, 300)
    assert not e[0].get("is_error") and rahmen(w) == []


def test_nach_dem_auftrag_weg():
    from dirigent.__main__ import Dirigent
    from dirigent.figur import Figur
    import queue
    d = object.__new__(Dirigent)
    d.k, d.protokoll, d.weg, d.wege, d.buehne = konfig.lies(), Protokoll(None), "api", {}, at.Buehne()
    d.mund = N(gesagt=[], sage=lambda t: None, still=lambda: None, spricht=threading.Event(), toent=threading.Event())
    d.freigabe, d.freigabe_post, d.ohr, d.arbeit, d.stopp = N(offen=False), queue.Queue(), None, None, threading.Event()
    d.figur = Figur(d.buehne.sende, auftrag=d.beschaeftigt)
    d.werkzeuge = Werkzeuge(Haende(), at.Augen(), d.buehne, d.mund, at.Freigabe(), d.k.regeln, d.protokoll, d.stopp)
    d.hand, d._eigenes_fenster_weg, d.schirm_melden = at.Haende(), lambda: None, lambda: None

    def auftrag(text, markierung=None):
        d.werkzeuge.neues_bild()
        bx, by = d.werkzeuge.abbild.zum_bild(300, 500)
        d.werkzeuge.runde([at.ruf("left_click", True, coordinate=[bx, by])])
        return Ergebnis("fertig", "Erledigt.")
    d.hirn = N(auftrag=auftrag)
    d.auftrag("Klick")
    d.arbeit.join(3)
    arten = [p for p in d.buehne.post if p.get("art") == "arbeit"]
    assert arten[0]["an"] is True and arten[-1] == {"art": "arbeit", "an": False}


def test_buehne_kennt_den_befehl_und_faengt_keine_klicks():
    seite = buehne.seite()
    assert 'id="arbeit"' in seite and "Dirigent arbeitet hier" in seite and "arbeit: setzeArbeit" in seite
    css = (konfig.WURZEL / "dirigent" / "web" / "buehne.css").read_text(encoding="utf-8")
    regel = css[css.index("#arbeit{"):css.index("}", css.index("#arbeit{"))]
    assert "pointer-events:none" in regel and "var(--mint" in regel and "animation" not in regel and "transition" not in regel
