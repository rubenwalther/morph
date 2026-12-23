"""Modus "immer zuhören": jeder Satz ist ein Auftrag, ohne "Morph"; Magenta-Rand; eigene Stimme zählt
nur als "Stopp"; Sätze unter zwei Wörtern und Whisper-Erfindungen zählen nicht; "abschicken" braucht weiter die Sprechtaste."""
import queue
import sys
import threading
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import konfig, ohr, weiche  # noqa: E402
from dirigent.freigabe import Freigabe  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402

KENNT = lambda n: False  # noqa: E731


@pytest.mark.parametrize("satz,teile", [
    ("Hör immer zu", ("immer",)), ("Hör ab jetzt immer zu!", ("immer",)), ("Immer zuhören", ("immer",)),
    ("Hör ohne Morph zu", ("immer",)), ("Dauerzuhören an", ("immer",)), ("Hör bitte die ganze Zeit zu", ("immer",)),
    ("Nur noch auf Morph", ("morph",)), ("Hör nur noch auf Morph.", ("morph",)), ("Nur auf Morph hören", ("morph",)),
    ("Hör nicht mehr immer zu", ("morph",)), ("Dauerzuhören aus", ("morph",))])
def test_feste_befehle(satz, teile):
    b = weiche.verstehe(satz, KENNT)
    assert (b.art, b.teile) == ("ohr", teile)


@pytest.mark.parametrize("satz,art", [("Hör nicht mehr zu", "schlaf"), ("Hör mal zu, was ich sage", "frei"),
                                      ("Hör immer zu und mach Musik an", "frei"), ("Schwarm: hör immer zu", "schwarm")])
def test_nur_ganze_saetze(satz, art):
    assert weiche.verstehe(satz, KENNT).art == art


@pytest.mark.parametrize("satz,soll", [("Untertitel der Amara.org-Community", True), ("Untertitel im Auftrag des ZDF", True),
                                       ("Vielen Dank.", True), ("Danke fürs Zuschauen!", True),
                                       ("Öffne die ARD Mediathek", False), ("Mach die Standard-Einstellungen auf", False),
                                       ("Mach die Untertitel an", False), ("Zeig mir das Copyright der Seite", False),
                                       ("Abonniere den Newsletter von Digitec", False)])
def test_halluzinationen(satz, soll):
    assert weiche.halluzination(satz) is soll


# -- im Hauptprogramm --------------------------------------------------------------------------------------------------
class Mund:
    def __init__(self):
        self.gesagt, self.spricht, self.toent = [], threading.Event(), threading.Event()
    def sage(self, t): self.gesagt.append(t)
    def still(self): self.spricht.clear()


def dirigent(tmp_path, modus="immer", monkeypatch=None):
    from dirigent.__main__ import Dirigent
    if monkeypatch is not None:
        for name in ("einstellungen.toml", "regeln.toml"):
            (tmp_path / name).write_text((konfig.WURZEL / name).read_text(encoding="utf-8"), encoding="utf-8")
        monkeypatch.setattr(konfig, "WURZEL", tmp_path)
    d = object.__new__(Dirigent)
    d.k = konfig.lies(tmp_path if monkeypatch is not None else konfig.WURZEL)
    d.k["ohr"]["modus"] = modus
    d.protokoll, d.weg, d.buehne, d.mund = Protokoll(None), "api", at.Buehne(), Mund()
    d.freigabe, d.freigabe_post = N(offen=False), queue.Queue()
    d.ohr, d.arbeit, d.stopp = N(zuhoeren=threading.Event()), None, threading.Event()
    d.apps, d.haende, d.umkreise = N(finde=lambda n: None), N(finde_fenster=lambda n: None), N(hat=lambda: False)
    d.figur = at.figur(d.buehne)
    d.auftraege = []
    d.auftrag = lambda text, befehl=None, markierung=None: d.auftraege.append(text)
    return d


def test_immer_jeder_satz_ist_ein_auftrag(tmp_path):
    d = dirigent(tmp_path)
    d._satz("Öffne mir die Wettervorhersage", False)
    assert d.auftraege == ["Öffne mir die Wettervorhersage"]


def test_weckwort_modus_bleibt_wie_er_war(tmp_path):
    d = dirigent(tmp_path, "morph")
    d._satz("Öffne mir die Wettervorhersage", False)
    d._satz("Morph, öffne den Kalender", False)
    assert d.auftraege == ["öffne den Kalender"]


@pytest.mark.parametrize("satz", ["Ja", "ähm", "Untertitel im Auftrag des ZDF", "Vielen Dank."])
def test_immer_ignoriert_einzelwoerter_und_erfundenes(tmp_path, satz):
    d = dirigent(tmp_path)
    d._satz(satz, False)
    assert d.auftraege == [] and not d.stopp.is_set()


def test_immer_feste_befehle_auch_mit_einem_wort(tmp_path):
    d = dirigent(tmp_path)
    d._satz("Stopp", False)
    assert d.stopp.is_set()
    d._satz("Schlaf", False)
    assert d.figur.schlaeft


def test_immer_eigene_stimme_nur_stopp(tmp_path):
    d = dirigent(tmp_path)
    d._satz("Das Wetter morgen ist sonnig", False, eigen=True)  # seine eigene Stimme aus dem Lautsprecher
    d.mund.spricht.set()
    d._satz("Öffne bitte den Kalender", False)  # während er spricht
    assert d.auftraege == [] and not d.stopp.is_set()
    d._satz("Stopp", False, eigen=True)
    assert d.stopp.is_set()


def test_immer_mit_taste_geht_auch_waehrend_er_spricht(tmp_path):
    d = dirigent(tmp_path)
    d.mund.spricht.set()
    d._satz("Öffne den Kalender", True, eigen=True)
    assert d.auftraege == ["Öffne den Kalender"]


def test_immer_abschicken_braucht_weiter_die_taste(tmp_path):
    """Gegenprobe-Kern: Im Modus immer geht ein Satz an die offene Karte mit mit_taste=False. Ein "abschicken" ohne Taste gibt
    nie frei, auch nicht im Modus immer."""
    d = dirigent(tmp_path)
    d.freigabe.offen = True
    d._satz("Abschicken", False)
    assert d.freigabe_post.get_nowait()[:2] == ("Abschicken", False)
    q, stopp, b, m = queue.Queue(), threading.Event(), at.Buehne(), at.Mund()
    f = Freigabe(b, m, q, lambda: False, stopp, 1, 1, Protokoll(None))
    threading.Timer(0.1, lambda: q.put(("abschicken", False, 0))).start()
    assert f.frage("Mail senden", "Gmail", "Hallo") is False


def test_umschalten_merkt_und_zeigt_rand(tmp_path, monkeypatch):
    d = dirigent(tmp_path, "morph", monkeypatch)
    assert d.fest(weiche.verstehe("Hör immer zu", KENNT)) is True
    assert konfig.lies(tmp_path)["ohr"]["modus"] == "immer" and d.ohr.zuhoeren.is_set()
    assert {"art": "rand", "an": True, "leise": False} in d.buehne.post and "immer zu" in d.mund.gesagt[-1]
    d.mund.toent.set()
    d._rand_pruefen()
    assert d.buehne.post[-1] == {"art": "rand", "an": True, "leise": True}
    d.fest(weiche.verstehe("Nur noch auf Morph", KENNT))
    raender = [x for x in d.buehne.post if x["art"] == "rand"]
    assert konfig.lies(tmp_path)["ohr"]["modus"] == "morph" and raender[-1]["an"] is False


def test_schlaf_nimmt_den_rand_weg(tmp_path, monkeypatch):
    d = dirigent(tmp_path, "immer", monkeypatch)
    d.ohr.zuhoeren.set()
    d._rand_pruefen()
    assert d.buehne.post[-1]["an"] is True
    d._satz("Schlaf", False)
    d._rand_pruefen()
    assert [x for x in d.buehne.post if x["art"] == "rand"][-1]["an"] is False


def test_vorgabe_ist_weckwort(tmp_path):
    d = dirigent(tmp_path, "morph")
    del d.k["ohr"]["modus"]  # ältere einstellungen.toml ohne die Zeile
    assert d.immer() is False


# -- Ohr: was während der eigenen Stimme aufgenommen wurde, ist markiert -------------------------------------------------
def test_ohr_markiert_eigene_stimme_mit_nachhall():
    import numpy as np
    k = {"immer_zuhoeren": True, "mikrofon": "", "sprache": "de", "modus": "immer"}
    toent = threading.Event()
    o = ohr.Ohr(None, k, lambda: False, toent=toent)
    o.zuhoeren.set()
    uhr = {"t": 100.0}
    o._uhr = lambda: uhr["t"]
    gesehen = []
    o._weiter = lambda ton, mit, eigen=False: gesehen.append(eigen)
    laut, leise = np.full(480, 0.05, np.float32), np.zeros(480, np.float32)
    # 1. Satz: seine Stimme selbst (Ton an). 2. Satz: beginnt 0.3 s nach seiner Stimme, die das Mikrofon nicht hörte (Nachhall).
    # 3. Satz: lange danach, das ist der Nutzer.
    ablauf = ([(laut, True)] * 40 + [(leise, False)] * 30
              + [(leise, True)] * 20 + [(leise, False)] * 10 + [(laut, False)] * 40 + [(leise, False)] * 30
              + [(leise, False)] * 60 + [(laut, False)] * 40 + [(leise, False)] * 30)

    def naechster():
        if not ablauf:
            raise SystemExit
        b, an = ablauf.pop(0)
        (toent.set if an else toent.clear)()
        uhr["t"] += 0.03
        return b
    o._ton = type("Q", (), {"get": staticmethod(naechster)})()
    with pytest.raises(SystemExit):
        o._schleife()
    assert gesehen == [True, True, False]


def test_hauptschleife_reicht_eigen_weiter():
    quelle = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    assert "text, mit_taste, dauer, *rest = self.ohr.saetze.get(" in quelle and "eigen=bool(rest and rest[0])" in quelle
    assert "toent=self.mund.toent" in quelle


@pytest.mark.parametrize("satz", ["Freihandmodus an", "Hör ohne Taste zu", "Hands-free mode on", "Ich will die Sprechtaste nicht mehr halten"])
def test_auch_die_neuen_saetze_brauchen_einmal_die_taste(satz):
    """Sonst könnte ein Video das Weckwort sagen und danach alles sagen."""
    assert weiche.nur_mit_taste(weiche.verstehe(satz, KENNT), False) == "immer"
    assert not weiche.nur_mit_taste(weiche.verstehe("Freihandmodus aus", KENNT))


def test_claude_stellt_um_was_er_frueher_nur_aufzaehlen_konnte():
    """"Dafür gibt es keine Einstellung" war falsch. Statt einer langen Liste von Sätzen in der Anweisung stellt Claude es selbst um (Werkzeug einstellung), und jeder Satz dort geht."""
    from dirigent import hirn, werkzeuge
    for satz, art in [("Hör immer zu", "ohr"), ("Nur noch auf das Weckwort", "ohr"), ("Persistent-Modus an", "persistent"), ("Effort auf max", "denken"), ("Videomodus an", "videomodus"), ("Red nicht so viel", "knapp"),
                      ("Red wieder normal", "knapp"), ("Auf Englisch umstellen", "sprache"), ("Arbeite auf dem linken Bildschirm", "arbeitsschirm"), ("Folge der Maus", "arbeitsschirm")]:
        assert weiche.verstehe(satz, KENNT).art == art and weiche.verstehe(werkzeuge.UMSTELLEN[satz], KENNT, ["morph"]).art == art, satz
    assert "`einstellung` mit was = satz" in hirn.SYSTEM and "Sagen Sie nie, das könnten Sie nicht" in hirn.SYSTEM and "`anleitung`" in hirn.SYSTEM