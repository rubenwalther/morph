"""Claude stellt auf Wunsch um (einstellung mit was = satz): nach dem Auftrag, durch das Programm; mehr Rechte nur nach einer Rückfrage."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import werkzeuge  # noqa: E402
from dirigent.weiche import verstehe  # noqa: E402
from test_alltag import bau, fertig  # noqa: E402,F401


@pytest.mark.parametrize("de, en", werkzeuge.UMSTELLEN.items())
def test_jeder_satz_ist_ein_fester_befehl_in_beiden_sprachen(de, en):
    a, b = verstehe(de), verstehe(en)
    assert a.art not in ("frei", "leer") and (a.art, a.teile) == (b.art, b.teile)


def bitte(d, satz, wert, taste=True, davor=None):
    d.werkzeuge.einstellen = d.claude_stellt_um
    d.gemacht = []
    d.fest = lambda b: d.gemacht.append((b.art, b.teile)) or True
    d.claude.antworten = [*(davor or []), at.antwort(at.ruf("einstellung", was="satz", wert=wert)), at.antwort(at.text("OK"))]
    d.satz(satz, taste)
    fertig(d)
    return d


def test_mit_taste_geschieht_es_gleich(bau):  # noqa: F811
    d = bitte(bau(), "Überleg bitte ab jetzt viel gründlicher als vorher", "Effort auf max")
    assert d.gemacht == [("denken", ("max",))] and d.alltag.angebot is None


def test_mehr_rechte_nur_nach_einem_ja_mit_taste(bau):  # noqa: F811
    d = bitte(bau(), "Kannst du bitte in den Modus gehen, wo du mir die ganze Zeit zuhörst", "Hör immer zu")
    assert d.gemacht == [] and "«Hör immer zu»: Soll ich das tun?" in d.mund.gesagt[-1]
    d.satz("Ja", False)
    assert d.gemacht == []  # auch ein Video sagt Ja
    d.satz("Ja", True)
    assert d.gemacht == [("ohr", ("immer",))]


def test_ohne_taste_fragt_er_zuerst(bau):  # noqa: F811
    d = bitte(bau(), "Morph, red bitte ab jetzt nicht mehr so viel mit mir", "Stimme aus", taste=False)
    assert d.gemacht == [] and "Soll ich das tun?" in d.mund.gesagt[-1]


def test_was_sicherer_macht_geht_immer(bau):  # noqa: F811
    d = bitte(bau(), "Morph, hör bitte auf mir ständig zuzuhören, das nervt", "Nur noch auf das Weckwort", taste=False)
    assert d.gemacht == [("ohr", ("morph",))]


def test_ein_chat_stellt_nichts_um(bau):  # noqa: F811
    d = bau()
    d.chat.vom_chat = True
    assert "Abgelehnt" in d.claude_stellt_um("satz", "Hör immer zu") and not d._danach


def test_nur_die_sätze_der_liste(bau):  # noqa: F811
    d = bau()
    d.werkzeuge.einstellen = d.claude_stellt_um
    assert d.werkzeuge.runde([at.ruf("einstellung", was="satz", wert="opus")])[0]["is_error"]
    assert d.werkzeuge.runde([at.ruf("einstellung", was="modell", wert="Hör immer zu")])[0]["is_error"]


@pytest.mark.parametrize("antwort, gesagt", [("OK", []), ("OK.", []), ("Okay, das Video gibt es nicht mehr.", ["Okay, das Video gibt es nicht mehr."])])
def test_was_man_sieht_sagt_er_nicht(bau, antwort, gesagt):  # noqa: F811
    d = bau()
    d.claude.antworten = [at.antwort(at.text(antwort))]
    d.satz("Spiel das Video vom Regenwald ab", True)
    fertig(d)
    assert d.mund.gesagt == gesagt and any(p["art"] == "geschafft" for p in d.buehne.post) is not bool(gesagt)
