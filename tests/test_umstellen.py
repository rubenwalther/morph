"""Claude stellt auf Wunsch um (einstellung mit was = satz): nach dem Auftrag, durch das Programm; mehr Rechte nur nach einer Rückfrage. Der Videomodus
gilt sofort, auch mitten im Auftrag."""
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.tools import tool_list  # noqa: E402
from morph.language.understanding import understand  # noqa: E402
from test_alltag import bau, blasen, fertig  # noqa: E402,F401


@pytest.mark.parametrize("de, en", tool_list.FIXED_SETTINGS.items())
def test_jeder_satz_ist_ein_fester_befehl_in_beiden_sprachen(de, en):
    a, b = understand(de), understand(en)
    assert a.kind not in ("frei", "leer") and (a.kind, a.parts) == (b.kind, b.parts)


def test_was_im_app_menue_steht_kann_auch_claude_umstellen():
    """Am 23.12. sagte er "umstellen kann ich es nicht selbst, sagen Sie «Mach die Tafel hell»": Das neue Aussehen fehlte in seiner Liste. Was man im Menü wählen kann, gehört hinein;
    Modell, Weg und Konto haben eigene Werte."""
    from morph.app import app
    kann = {(b.kind, b.parts) for b in map(understand, tool_list.FIXED_SETTINGS)}
    menue = [(titel, satz) for titel, eintraege in app.SUBMENUS if titel not in ("Modell", "Weg", "Konto") for satz in eintraege.values()]
    assert menue and [(t, s) for t, s in menue if (understand(s).kind, understand(s).parts) not in kann] == []


def test_worauf_er_hoert_steht_auch_in_seiner_liste():
    """Im Fenster ein Klick, und Claude sagte: "ganz auf die Taste kann ich selbst nicht schalten ... in der Datei einstellungen.toml". Jede Wahl dort hat einen Satz."""
    from morph.common import settings_catalog
    wahl = {"morph": "name"}
    assert {wahl.get(b.parts[0], b.parts[0]) for b in map(understand, tool_list.FIXED_SETTINGS) if b.kind == "ohr"} == set(settings_catalog.LISTENING_MODES)


@pytest.mark.parametrize("satz, gilt", [("Hör nur auf die Taste", "taste"), ("Hör ab jetzt nur noch zu, wenn ich die Taste drücke", "taste"), ("Only listen when I hold the key", "taste"), ("Nur mit der Taste", "taste"),
                                        ("Hör wieder auf deinen Namen", "name"), ("Hör wieder auf Morph", "name"), ("Nur noch auf Morph", "name"), ("Hör immer zu", "immer"), ("Hör auf, Morph", None)])
def test_worauf_er_hoert_auch_gesagt(bau, satz, gilt):  # noqa: F811
    """Und es stimmt danach auch: "Ab jetzt höre ich nur noch auf Morph" liess früher das Mikrofon zu, wenn nur die Taste eingestellt war."""
    from morph.common import settings_catalog
    for davor in settings_catalog.LISTENING_MODES:
        d = bau()
        settings_catalog.change(d, settings_catalog.LISTENING, davor)
        d.take_sentence(satz, True)
        fertig(d)
        assert settings_catalog.listening_mode(d.config.values) == (gilt or davor) and d.ear.listening.is_set() is ((gilt or davor) != "taste"), davor
        assert gilt is None or settings_catalog.listening_mode(configuration.read(configuration.ROOT).values) == gilt
        assert gilt != "taste" or d.voice.said[-1].startswith(("Ab jetzt höre ich nur noch zu, wenn Sie", "From now on I only listen while"))


@pytest.mark.parametrize("wert, seite", [("Zeig mir deine Einstellungen", "einstellungen"), ("Zeig mir dein Protokoll", "protokoll")])
def test_sein_fenster_oeffnet_er_selbst(bau, wert, seite, monkeypatch, capsys):  # noqa: F811
    """"Mach mal dein Fenster mit den Einstellungen auf": "Das Fenster kann ich nicht selbst aufmachen, aber es öffnet sich, wenn Sie ...", so der echte Claude."""
    from morph.app import app_link
    monkeypatch.setenv("DIRIGENT_APP_PID", "1")
    gesendet = []
    monkeypatch.setattr(app_link, "is_app_connected", lambda: True)
    monkeypatch.setattr(app_link, "send", lambda art, daten=None: gesendet.append(art))
    d = bau()
    d.tools.brain.change_setting = d.claude_changes
    d.claude.antworten = [at.antwort(at.ruf("einstellung", was="satz", wert=wert)), at.antwort(at.text("OK"))]
    d.take_sentence("Mach mal das Fenster dazu auf, ich will etwas nachsehen", True)
    fertig(d)
    assert gesendet == ["einstellungen"] if seite == "einstellungen" else "protokoll" in capsys.readouterr().out
    assert d.everyday.offer is None


def test_das_aussehen_stellt_er_selbst_um(bau):  # noqa: F811
    d = bitte(bau(), "Mir gefällt das so dunkel nicht, geht das auch freundlicher?", "Mach die Tafel hell")
    assert d.gemacht == [("aussehen", ("hell",))] and d.everyday.offer is None


def test_die_sperre_fuer_zahlwoerter_geht_nur_nach_einem_ja_auf(bau):  # noqa: F811
    d = bitte(bau(), "Nimm bitte die Sperre für Bezahlseiten weg", "Zahlwörter-Sperre aus")
    assert d.gemacht == [] and "Soll ich Fenster mit Wörtern wie Payment freigeben?" in d.voice.said[-1]


def bitte(d, satz, wert, taste=True, davor=None):
    d.tools.brain.change_setting = d.claude_changes
    d.gemacht = []
    d.run_fixed = lambda command: d.gemacht.append((command.kind, command.parts)) or True
    d.claude.antworten = [*(davor or []), at.antwort(at.ruf("einstellung", was="satz", wert=wert)), at.antwort(at.text("OK"))]
    d.take_sentence(satz, taste)
    fertig(d)
    return d


def test_mit_taste_geschieht_es_gleich(bau):  # noqa: F811
    d = bitte(bau(), "Überleg bitte ab jetzt viel gründlicher als vorher", "Effort auf max")
    assert d.gemacht == [("denken", ("max",))] and d.everyday.offer is None


def test_mehr_rechte_nur_nach_einem_ja_mit_taste(bau):  # noqa: F811
    d = bitte(bau(), "Kannst du bitte in den Modus gehen, wo du mir die ganze Zeit zuhörst", "Hör immer zu")
    assert d.gemacht == [] and "Soll ich ab jetzt immer zuhören" in d.voice.said[-1]
    d.take_sentence("Ja", False)
    assert d.gemacht == []  # auch ein Video sagt Ja
    d.take_sentence("Ja", True)
    assert d.gemacht == [("ohr", ("immer",))]


def test_ohne_taste_fragt_er_zuerst(bau):  # noqa: F811
    d = bitte(bau(), "Morph, red bitte ab jetzt nicht mehr so viel mit mir", "Stimme aus", taste=False)
    assert d.gemacht == [] and "Soll ich das tun?" in d.voice.said[-1]


def test_was_sicherer_macht_geht_immer(bau):  # noqa: F811
    d = bitte(bau(), "Morph, hör bitte auf mir ständig zuzuhören, das nervt", "Nur noch auf das Weckwort", taste=False)
    assert d.gemacht == [("ohr", ("morph",))]


def test_ein_chat_stellt_nichts_um(bau):  # noqa: F811
    d = bau()
    d.chat.task_from_chat = True
    assert "Abgelehnt" in d.claude_changes("satz", "Hör immer zu") and not d._after_task


def test_nur_die_sätze_der_liste(bau):  # noqa: F811
    d = bau()
    d.tools.brain.change_setting = d.claude_changes
    assert d.tools.run_round([at.ruf("einstellung", was="satz", wert="opus")])[0]["is_error"]
    assert d.tools.run_round([at.ruf("einstellung", was="modell", wert="Hör immer zu")])[0]["is_error"]


@pytest.mark.parametrize("antwort, gesagt", [("OK", []), ("OK.", []), ("Okay, das Video gibt es nicht mehr.", ["Okay, das Video gibt es nicht mehr."])])
def test_was_man_sieht_sagt_er_nicht(bau, antwort, gesagt):  # noqa: F811
    d = bau()
    d.claude.antworten = [at.antwort(at.ruf("wische")), at.antwort(at.text(antwort))]
    d.take_sentence("Spiel das Video vom Regenwald ab", True)
    fertig(d)
    assert d.voice.said == gesagt and any(p["art"] == "geschafft" for p in d.stage.post) is not bool(gesagt)


# -- Der Videomodus gilt sofort -------------------------------
def im_auftrag(d, geschaltet):
    """Ein Auftrag, der noch läuft; geschaltet: was die Bühne gesagt bekam."""
    d.curtain.switch = lambda is_on: geschaltet.append(is_on) or True
    d.claude.warte = threading.Event()
    d.take_sentence("Such die Folien von heute", True)
    return d


def video(d): return (d.config.values.get("buehne") or {}).get("videomodus")


@pytest.mark.parametrize("satz, taste", [("Videomodus an", True), ("Video mode on", True), ("Morph, Videomodus an", True)])
def test_videomodus_mitten_im_auftrag_sofort(bau, satz, taste):  # noqa: F811
    geschaltet = []
    d = im_auftrag(bau(), geschaltet)
    d.take_sentence(satz, taste)
    assert geschaltet == [True] and video(d) is True and d.is_busy() and not d.everyday.noted
    assert d.voice.said == [] and "Aufnahmen zeigen jetzt die Figur, und ich bin stumm." in blasen(d) and d.voice.muted is True  # kein Wort dazwischen, und stumm ist er auch gleich
    d.take_sentence("Videomodus aus", True)
    assert geschaltet == [True, False] and video(d) is False and d.voice.muted is False and d.is_busy()
    d.claude.warte.set()
    fertig(d)
    assert len(d.claude.auftraege) == 1 and d.voice.said == ["Erledigt."] and not getattr(d, "_mute_afterwards", False)


def test_ohne_taste_fragt_er_auch_beim_videomodus_erst_danach(bau):  # noqa: F811
    geschaltet = []
    d = im_auftrag(bau(), geschaltet)
    d.take_sentence("Morph, Videomodus an", False)
    assert geschaltet == [] and len(d.everyday.noted) == 1
    d.claude.warte.set()
    fertig(d)
    assert geschaltet == [] and "Soll ich das tun?" in d.voice.said[-1]


def test_antwortet_die_buehne_nicht_bleibt_er_aus(bau):  # noqa: F811
    d = im_auftrag(bau(), [])
    d.curtain.switch = lambda is_on: False
    d.take_sentence("Videomodus an", True)
    assert video(d) is not True and "geht gerade nicht" in blasen(d) and not d.voice.muted and d.voice.said == []
    d.claude.warte.set()
    fertig(d)


def test_stellt_claude_ihn_um_gilt_er_fuer_den_rest_des_auftrags(bau):  # noqa: F811
    d, bilder = bau(), []
    d.curtain.switch = lambda is_on: bilder.append(("an", is_on)) or True
    alt = d.tools.eyes.image
    d.tools.eyes.image = lambda *a: bilder.append("bild") or alt(*a)
    d.tools.brain.change_setting = d.claude_changes
    d.claude.antworten = [at.antwort(at.ruf("einstellung", was="satz", wert="Videomodus an")), at.antwort(at.ruf("screenshot", True)), at.antwort(at.text("OK"))]
    d.take_sentence("Geh bitte in den Modus, in dem man dich im Video sieht", True)
    fertig(d)
    assert bilder == ["bild", ("an", True), "bild"] and video(d) is True and not d._after_task and d.voice.muted is True
    assert d.voice.said == [] and "Aufnahmen zeigen jetzt die Figur" in blasen(d)


def test_ohne_taste_stellt_claude_ihn_erst_nach_einem_ja_um(bau):  # noqa: F811
    d = bitte(bau(), "Morph, geh bitte in den Modus, in dem man dich im Video sieht", "Videomodus an", taste=False)
    assert d.gemacht == [] and video(d) is not True and "«Videomodus an»: Soll ich das tun?" in d.voice.said[-1]
