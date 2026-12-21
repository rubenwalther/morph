"""Zustand der Figur. Eine Regel in dirigent/figur.py, Uhr ersetzt."""
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import konfig  # noqa: E402
from dirigent.figur import Figur  # noqa: E402
from dirigent.hirn import Ergebnis  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import Werkzeuge  # noqa: E402


class Uhr:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t
    def weiter(self, s): self.t += s


class Lage:
    """Was gerade wirklich ist; jede Quelle ein Schalter."""
    def __init__(self): self.taste = self.auftrag = self.toent = self.karte = self.bereitet = False


def bau():
    b, u, lage = at.Buehne(), Uhr(), Lage()
    f = Figur(b.sende, taste=lambda: lage.taste, auftrag=lambda: lage.auftrag, toent=lambda: lage.toent,
              karte=lambda: lage.karte, bereitet=lambda: lage.bereitet, uhr=u)
    return f, b, u, lage


def gesendet(b):
    return [p["zustand"] for p in b.post if p["art"] == "zustand"]


def test_weckwort_allein_hoert_acht_sekunden_dann_ruht():
    f, b, u, _ = bau()
    f.pruefe()
    f.wach()
    assert f.pruefe() == "listening"
    u.weiter(7.9)
    assert f.pruefe() == "listening"
    u.weiter(0.2)
    assert f.pruefe() == "idle" and gesendet(b) == ["idle", "listening", "idle"]


def test_sprechtaste_nur_solange_gehalten():
    f, b, u, lage = bau()
    lage.taste = True
    assert f.pruefe() == "listening"
    lage.taste = False
    assert f.pruefe() == "idle"


def test_ganzer_auftrag_mit_karte_und_stimme():
    f, b, u, lage = bau()
    f.pruefe()
    lage.auftrag = True
    assert f.pruefe() == "thinking"
    lage.karte = True
    assert f.pruefe() == "confirm"
    lage.karte = False
    assert f.pruefe() == "thinking"  # nach der Karte wieder "denkt", solange der Auftrag läuft
    lage.auftrag, lage.bereitet = False, True  # Auftrag fertig, die Stimme wird vorbereitet (Chirp übers Netz)
    assert f.pruefe() == "thinking"
    lage.toent = True
    assert f.pruefe() == "speaking"
    lage.toent = lage.bereitet = False
    assert f.pruefe() == "idle"
    assert gesendet(b) == ["idle", "thinking", "confirm", "thinking", "speaking", "idle"]


def test_nie_spricht_ohne_ton():
    f, b, u, lage = bau()
    lage.bereitet = True  # Stimme aus oder Text leer: es kommt nie Ton
    assert f.pruefe() == "thinking"
    lage.bereitet = False
    assert f.pruefe() == "idle" and "speaking" not in gesendet(b)


def test_fehler_kurz_rot_dann_wieder_der_wirkliche_zustand():
    f, b, u, lage = bau()
    lage.auftrag = True
    f.fehler()
    assert f.pruefe() == "error"
    u.weiter(0.81)
    assert f.pruefe() == "thinking"  # früher: nach 0.8 s "ruht", obwohl er noch arbeitete


def test_notstopp_kurz_grau_dann_ruht():
    f, b, u, lage = bau()
    f.wach()
    f.halt()
    assert f.pruefe() == "stopped"
    u.weiter(1.6)
    assert f.pruefe() == "idle"  # auch das "Morph"-Fenster ist zu


def test_schlaf_bleibt_grau_bis_geweckt():
    f, b, u, lage = bau()
    f.schlafen(True)
    u.weiter(60)
    assert f.pruefe() == "stopped"
    lage.taste = True
    assert f.pruefe() == "listening"
    lage.taste = False
    f.schlafen(False)
    assert f.pruefe() == "idle"


def test_vorrang_karte_vor_taste_vor_stimme():
    f, b, u, lage = bau()
    lage.toent = lage.taste = lage.karte = True
    assert f.pruefe() == "confirm"
    lage.karte = False
    assert f.pruefe() == "listening"
    lage.taste = False
    assert f.pruefe() == "speaking"


def test_sendet_nur_aenderungen_und_ueberlebt_kaputte_quelle():
    b = at.Buehne()
    f = Figur(b.sende, taste=lambda: 1 / 0)
    for _ in range(5):
        f.pruefe()
    assert gesendet(b) == ["idle"]


# -- im Hauptprogramm ----------------------------------------------------------------------------------------------------
class Mund:
    def __init__(self):
        self.gesagt, self.spricht, self.toent = [], threading.Event(), threading.Event()
    def sage(self, t): self.gesagt.append(t)
    def still(self): pass


def dirigent(uhr=None):
    from dirigent.__main__ import Dirigent
    d = object.__new__(Dirigent)
    d.k, d.protokoll, d.weg, d.buehne, d.mund = konfig.lies(), Protokoll(None), "api", at.Buehne(), Mund()
    d.freigabe, d.ohr, d.arbeit, d.stopp = N(offen=False), None, None, threading.Event()
    d.apps, d.haende = N(finde=lambda n: None), N(finde_fenster=lambda n: None)
    d.umkreise = N(hat=lambda: False)
    d.figur = Figur(d.buehne.sende, auftrag=d.beschaeftigt, toent=d.mund.toent.is_set, karte=lambda: d.freigabe.offen,
                    bereitet=d.mund.spricht.is_set, uhr=uhr or time.monotonic)
    return d


def test_hauptprogramm_weckwort_allein_und_zurueck():
    u = Uhr()
    d = dirigent(u)
    d._satz("Morph", False)
    assert d.figur.pruefe() == "listening"
    u.weiter(8.1)
    assert d.figur.pruefe() == "idle"


def test_hauptprogramm_weckwort_dann_satz_schliesst_das_hoerfenster():
    u = Uhr()
    d = dirigent(u)
    auftraege = []
    d.auftrag = lambda text, befehl=None, markierung=None: auftraege.append(text)
    d._satz("Morph", False)
    d._satz("Wie spät ist es", False)
    assert auftraege == ["Wie spät ist es"] and d.figur.wach_bis == 0 and d.figur.pruefe() == "idle"


def test_hauptprogramm_auftrag_denkt_und_spricht_nie_ohne_ton():
    d = dirigent()
    d.werkzeuge = Werkzeuge(at.Haende(), at.Augen(), d.buehne, d.mund, at.Freigabe(), d.k.regeln, d.protokoll, d.stopp)
    d.hand, d._eigenes_fenster_weg, d.schirm_melden = at.Haende(), lambda: None, lambda: None
    los = threading.Event()
    d.hirn = N(auftrag=lambda text, markierung=None: (los.wait(2), Ergebnis("fertig", "Erledigt."))[1])
    d.auftrag("Mach etwas")
    assert d.figur.pruefe() == "thinking"
    los.set()
    d.arbeit.join(2)
    assert d.mund.gesagt == ["Erledigt."] and d.figur.pruefe() == "idle"  # die Attrappe tönt nie
    assert "speaking" not in gesendet(d.buehne)
    assert {"art": "sage", "text": "Erledigt."} in d.buehne.post


def test_hauptprogramm_fehler_und_notstopp():
    u = Uhr()
    d = dirigent(u)
    d._fehler_zeigen("Gesperrt")
    assert d.figur.pruefe() == "error" and {"art": "sage", "text": "Gesperrt", "rot": True} in d.buehne.post
    u.weiter(1)
    assert d.figur.pruefe() == "idle"
    d.notstopp()
    assert d.figur.pruefe() == "stopped" and d.stopp.is_set()
    u.weiter(2)
    assert d.figur.pruefe() == "idle"


def test_pfoertner_sperre_geht_ueber_die_figur():
    w = Werkzeuge(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), konfig.lies().regeln, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    gezeigt = []
    w.fehler_zeigen = gezeigt.append
    w.haende.fokus = w.haende.fokus.__class__("chrome.exe", "Login", "Passwort", "edit", True)
    assert w.runde([at.ruf("type", True, text="geheim")])[0]["is_error"] and gezeigt == ["Gesperrt"]
    assert not any(p.get("art") == "zustand" for p in w.buehne.post)  # die Werkzeuge setzen keinen Zustand mehr selbst


def test_niemand_setzt_den_zustand_von_hand():
    import ast
    text = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    klasse = next(n for n in ast.parse(text).body if isinstance(n, ast.ClassDef) and n.name == "Dirigent")
    quelle = ast.get_source_segment(text, klasse)  # die Prüfleiter (Stufe buehne) darf Zustände direkt zeigen
    assert '"art": "zustand"' not in quelle and "self.zustand(" not in quelle
    js = (konfig.WURZEL / "dirigent" / "web" / "buehne.js").read_text(encoding="utf-8")
    assert "setzeZustand('thinking')" not in js and "setzeZustand('idle'), 800" not in js
