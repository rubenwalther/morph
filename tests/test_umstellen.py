"""Claude stellt auf Wunsch um (einstellung mit was = satz): nach dem Auftrag, durch das Programm; mehr Rechte nur nach einer Rückfrage. Der Videomodus
gilt sofort, auch mitten im Auftrag."""
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import konfig, werkzeuge  # noqa: E402
from dirigent.weiche import verstehe  # noqa: E402
from test_alltag import bau, blasen, fertig  # noqa: E402,F401


@pytest.mark.parametrize("de, en", werkzeuge.UMSTELLEN.items())
def test_jeder_satz_ist_ein_fester_befehl_in_beiden_sprachen(de, en):
    a, b = verstehe(de), verstehe(en)
    assert a.art not in ("frei", "leer") and (a.art, a.teile) == (b.art, b.teile)


def test_was_im_app_menue_steht_kann_auch_claude_umstellen():
    """Am 23.12. sagte er "umstellen kann ich es nicht selbst, sagen Sie «Mach die Tafel hell»": Das neue Aussehen fehlte in seiner Liste. Was man im Menü wählen kann, gehört hinein;
    Modell, Weg und Konto haben eigene Werte."""
    from dirigent import app
    kann = {(b.art, b.teile) for b in map(verstehe, werkzeuge.UMSTELLEN)}
    menue = [(titel, satz) for titel, eintraege in app.UNTERMENUES if titel not in ("Modell", "Weg", "Konto") for satz in eintraege.values()]
    assert menue and [(t, s) for t, s in menue if (verstehe(s).art, verstehe(s).teile) not in kann] == []


def test_worauf_er_hoert_steht_auch_in_seiner_liste():
    """Im Fenster ein Klick, und Claude sagte: "ganz auf die Taste kann ich selbst nicht schalten ... in der Datei einstellungen.toml". Jede Wahl dort hat einen Satz."""
    from dirigent import einstellungen
    wahl = {"morph": "name"}
    assert {wahl.get(b.teile[0], b.teile[0]) for b in map(verstehe, werkzeuge.UMSTELLEN) if b.art == "ohr"} == set(einstellungen.HOERT_WERTE)


@pytest.mark.parametrize("satz, gilt", [("Hör nur auf die Taste", "taste"), ("Hör ab jetzt nur noch zu, wenn ich die Taste drücke", "taste"), ("Only listen when I hold the key", "taste"), ("Nur mit der Taste", "taste"),
                                        ("Hör wieder auf deinen Namen", "name"), ("Hör wieder auf Morph", "name"), ("Nur noch auf Morph", "name"), ("Hör immer zu", "immer"), ("Hör auf, Morph", None)])
def test_worauf_er_hoert_auch_gesagt(bau, satz, gilt):  # noqa: F811
    """Und es stimmt danach auch: "Ab jetzt höre ich nur noch auf Morph" liess früher das Mikrofon zu, wenn nur die Taste eingestellt war."""
    from dirigent import einstellungen
    for davor in einstellungen.HOERT_WERTE:
        d = bau()
        einstellungen.setze(d, einstellungen.HOERT, davor)
        d.satz(satz, True)
        fertig(d)
        assert einstellungen.hoert(d.k.werte) == (gilt or davor) and d.ohr.zuhoeren.is_set() is ((gilt or davor) != "taste"), davor
        assert gilt is None or einstellungen.hoert(konfig.lies(konfig.WURZEL).werte) == gilt
        assert gilt != "taste" or d.mund.gesagt[-1].startswith(("Ab jetzt höre ich nur noch zu, wenn Sie", "From now on I only listen while"))


@pytest.mark.parametrize("wert, seite", [("Zeig mir deine Einstellungen", "einstellungen"), ("Zeig mir dein Protokoll", "protokoll")])
def test_sein_fenster_oeffnet_er_selbst(bau, wert, seite, monkeypatch, capsys):  # noqa: F811
    """"Mach mal dein Fenster mit den Einstellungen auf": "Das Fenster kann ich nicht selbst aufmachen, aber es öffnet sich, wenn Sie ...", so der echte Claude."""
    from dirigent import leitung
    monkeypatch.setenv("DIRIGENT_APP_PID", "1")
    gesendet = []
    monkeypatch.setattr(leitung, "app_da", lambda: True)
    monkeypatch.setattr(leitung, "sende", lambda art, daten=None: gesendet.append(art))
    d = bau()
    d.werkzeuge.einstellen = d.claude_stellt_um
    d.claude.antworten = [at.antwort(at.ruf("einstellung", was="satz", wert=wert)), at.antwort(at.text("OK"))]
    d.satz("Mach mal das Fenster dazu auf, ich will etwas nachsehen", True)
    fertig(d)
    assert gesendet == ["einstellungen"] if seite == "einstellungen" else "protokoll" in capsys.readouterr().out
    assert d.alltag.angebot is None


def test_das_aussehen_stellt_er_selbst_um(bau):  # noqa: F811
    d = bitte(bau(), "Mir gefällt das so dunkel nicht, geht das auch freundlicher?", "Mach die Tafel hell")
    assert d.gemacht == [("aussehen", ("hell",))] and d.alltag.angebot is None


def test_die_sperre_fuer_zahlwoerter_geht_nur_nach_einem_ja_auf(bau):  # noqa: F811
    d = bitte(bau(), "Nimm bitte die Sperre für Bezahlseiten weg", "Zahlwörter-Sperre aus")
    assert d.gemacht == [] and "Soll ich Fenster mit Wörtern wie Payment freigeben?" in d.mund.gesagt[-1]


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
    assert d.gemacht == [] and "Soll ich ab jetzt immer zuhören" in d.mund.gesagt[-1]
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
    d.claude.antworten = [at.antwort(at.ruf("wische")), at.antwort(at.text(antwort))]
    d.satz("Spiel das Video vom Regenwald ab", True)
    fertig(d)
    assert d.mund.gesagt == gesagt and any(p["art"] == "geschafft" for p in d.buehne.post) is not bool(gesagt)


# -- Der Videomodus gilt sofort -------------------------------
def im_auftrag(d, geschaltet):
    """Ein Auftrag, der noch läuft; geschaltet: was die Bühne gesagt bekam."""
    d.vorhang.schalten = lambda an: geschaltet.append(an) or True
    d.claude.warte = threading.Event()
    d.satz("Such die Folien von heute", True)
    return d


def video(d): return (d.k.werte.get("buehne") or {}).get("videomodus")


@pytest.mark.parametrize("satz, taste", [("Videomodus an", True), ("Video mode on", True), ("Morph, Videomodus an", True)])
def test_videomodus_mitten_im_auftrag_sofort(bau, satz, taste):  # noqa: F811
    geschaltet = []
    d = im_auftrag(bau(), geschaltet)
    d.satz(satz, taste)
    assert geschaltet == [True] and video(d) is True and d.beschaeftigt() and not d.alltag.vorgemerkt
    assert d.mund.gesagt == [] and "Aufnahmen zeigen jetzt die Figur, und ich bin stumm." in blasen(d) and d.mund.stumm is True  # kein Wort dazwischen, und stumm ist er auch gleich
    d.satz("Videomodus aus", True)
    assert geschaltet == [True, False] and video(d) is False and d.mund.stumm is False and d.beschaeftigt()
    d.claude.warte.set()
    fertig(d)
    assert len(d.claude.auftraege) == 1 and d.mund.gesagt == ["Erledigt."] and not getattr(d, "_stumm_danach", False)


def test_ohne_taste_fragt_er_auch_beim_videomodus_erst_danach(bau):  # noqa: F811
    geschaltet = []
    d = im_auftrag(bau(), geschaltet)
    d.satz("Morph, Videomodus an", False)
    assert geschaltet == [] and len(d.alltag.vorgemerkt) == 1
    d.claude.warte.set()
    fertig(d)
    assert geschaltet == [] and "Soll ich das tun?" in d.mund.gesagt[-1]


def test_antwortet_die_buehne_nicht_bleibt_er_aus(bau):  # noqa: F811
    d = im_auftrag(bau(), [])
    d.vorhang.schalten = lambda an: False
    d.satz("Videomodus an", True)
    assert video(d) is not True and "geht gerade nicht" in blasen(d) and not d.mund.stumm and d.mund.gesagt == []
    d.claude.warte.set()
    fertig(d)


def test_stellt_claude_ihn_um_gilt_er_fuer_den_rest_des_auftrags(bau):  # noqa: F811
    d, bilder = bau(), []
    d.vorhang.schalten = lambda an: bilder.append(("an", an)) or True
    alt = d.werkzeuge.augen.bild
    d.werkzeuge.augen.bild = lambda *a: bilder.append("bild") or alt(*a)
    d.werkzeuge.einstellen = d.claude_stellt_um
    d.claude.antworten = [at.antwort(at.ruf("einstellung", was="satz", wert="Videomodus an")), at.antwort(at.ruf("screenshot", True)), at.antwort(at.text("OK"))]
    d.satz("Geh bitte in den Modus, in dem man dich im Video sieht", True)
    fertig(d)
    assert bilder == ["bild", ("an", True), "bild"] and video(d) is True and not d._danach and d.mund.stumm is True
    assert d.mund.gesagt == [] and "Aufnahmen zeigen jetzt die Figur" in blasen(d)


def test_ohne_taste_stellt_claude_ihn_erst_nach_einem_ja_um(bau):  # noqa: F811
    d = bitte(bau(), "Morph, geh bitte in den Modus, in dem man dich im Video sieht", "Videomodus an", taste=False)
    assert d.gemacht == [] and video(d) is not True and "«Videomodus an»: Soll ich das tun?" in d.mund.gesagt[-1]
