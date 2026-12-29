""""Er hat es nicht geschafft, seine neue Version zu holen. Da hat er mir gesagt, ja, dann machen Sie über die App." Was es im Menü und im Fenster der App gibt, löst er selbst aus,
und nach einer neuen Fassung tauscht sich auch die App in der Taskleiste aus. Geprüft wie auf seinem PC: ohne Taste, mit seinem Namen, "Karten: Nur bei Wichtigem"."""
import json
import os
import subprocess
import sys
import time

import pytest

import attrappen as at
from morph import __main__ as haupt
from morph.app import app, app_window, app_link
from morph.common import settings_catalog, configuration, texts
from morph.core import exit_codes
from morph.language.understanding import only_real_key, only_with_key, understand
from test_alltag import bau, karten  # noqa: F401
from test_app_anfang_ende import bereit, merkt, spiele  # noqa: F401
from test_karten_wichtig import sprich
from test_ohne_festen_satz import befehl, deutsch, pc, ruft  # noqa: F401
from test_ohnemodi import morph, uni  # noqa: F401


@pytest.fixture
def gesendet(monkeypatch):
    """Er läuft über die App; was er ihr schickt, steht hier."""
    aus = []
    monkeypatch.setenv("DIRIGENT_APP_PID", "4242")
    monkeypatch.setenv("DIRIGENT_APP_FASSUNG", app.installed_version())
    monkeypatch.setattr(app_link, "send", lambda art, daten=None: aus.append((art, daten)))
    return aus


def einzeln(name, neu): return at.ruf("einstellung", was="einzeln", name=name, neu=neu)


# -- 1. Er holt sie selbst ------------------------------------------------------------------------------------------------------------------------------


# -- 2. Die App tauscht sich aus --------------------------------------------------------------------------------------------------------------------------
def test_wann_er_die_app_austauscht():
    an = {"DIRIGENT_APP_PID": "4242", "DIRIGENT_APP_FASSUNG": "alt"}
    assert app.must_switch(an, "neu") and app.must_switch({"DIRIGENT_APP_PID": "4242"}, "neu")  # v8 nannte noch keine Fassung
    assert not app.must_switch(an, "alt") and not app.must_switch(an, "") and not app.must_switch({}, "neu")  # dieselbe, nicht lesbar, ohne App
    assert not app.must_switch(an | {"DIRIGENT_APP_FUER": "neu"}, "neu") and app.must_switch(an | {"DIRIGENT_APP_FUER": "neu"}, "noch neuer")  # nie im Kreis


NEUE = """import sys, time, pathlib
zettel = pathlib.Path(sys.argv[1]); {davor}
zettel.write_text("da")
while zettel.exists(): time.sleep(0.01)
zettel.with_name("uebernommen").write_text("ja")
"""


def test_erst_wenn_die_neue_dasteht_ist_sie_dran(tmp_path):
    befehle = []

    def starte(b):
        befehle.append(b)
        return subprocess.Popen([sys.executable, "-c", NEUE.format(davor=""), b[4]])
    assert app.switch_app(tmp_path, "4242", "neu", starte) and befehle[0][1:4] == ["-m", "morph.app", app.SUCCESSOR] and befehle[0][5:] == ["4242", "neu"]
    ende = time.monotonic() + 5
    while not (tmp_path / "uebernommen").exists() and time.monotonic() < ende:
        time.sleep(0.01)
    assert (tmp_path / "uebernommen").exists() and not list(tmp_path.glob("app_neu*")) and not (tmp_path / "app_nein.txt").exists()


@pytest.mark.parametrize("wie", ["stürzt ab", "hängt", "Windows lehnt ab"])
def test_kommt_die_neue_nicht_hoch_bleibt_die_alte(tmp_path, monkeypatch, wie):
    monkeypatch.setattr(app, "SWITCH_S", 0.4 if wie == "hängt" else 10.0)
    gestartet = []

    def starte(b):
        if wie == "Windows lehnt ab":
            raise PermissionError(13, "Zugriff verweigert")
        gestartet.append(subprocess.Popen([sys.executable, "-c", NEUE.format(davor="sys.exit(1)" if wie == "stürzt ab" else "time.sleep(60)"), b[4]]))
        return gestartet[-1]
    assert app.switch_app(tmp_path, "4242", "neu", starte) is False
    assert all(p.poll() is not None for p in gestartet) and not (tmp_path / "uebernommen").exists()  # keine zweite App bleibt hängen
    if gestartet:
        assert app.switch_app(tmp_path, "4242", "neu", starte) is False and len(gestartet) == 1  # nicht bei jedem Start wieder warten


@pytest.mark.parametrize("ging", [True, False])
def test_das_hauptprogramm_macht_platz_oder_laeuft_weiter(tmp_path, monkeypatch, ging, capsys):
    """Code 11 versteht jede alte App: Sie geht zu. Davor lädt er nichts und fragt nichts."""
    monkeypatch.setattr(configuration, "data_folder", lambda: tmp_path)
    monkeypatch.setenv("DIRIGENT_APP_PID", "4242")
    monkeypatch.setenv("DIRIGENT_APP_FASSUNG", "alt")
    monkeypatch.setattr(app, "switch_app", lambda daten, alt, hier: (daten, alt, hier) == (tmp_path, "4242", app.installed_version()) and ging)
    monkeypatch.setattr(haupt, "setup_before_start", lambda k: 77)  # so weit käme er sonst
    monkeypatch.setattr(haupt, "runs_as_admin", lambda: False)  # the machine of GitHub does
    assert haupt.main(["start"]) == (exit_codes.EXIT_ALL if ging else 77) and app.next_step(exit_codes.EXIT_ALL, False, 0) == "app_zu"


@pytest.fixture
def nachfolger(spiele, monkeypatch, tmp_path):  # noqa: F811
    """Die neue App von Anfang bis Ende, gerufen wie von wechsle()."""
    echte, zettel = app.main, tmp_path / "app_neu_1.txt"

    def los(tut, alte):
        monkeypatch.setattr(app, "main", lambda argv: echte([app.SUCCESSOR, str(zettel), str(alte), "fuer dies"]))
        return spiele(lambda s: tut(s, zettel))
    return los


def test_die_neue_app_wartet_bis_die_alte_zu_ist(nachfolger, merkt):  # noqa: F811
    alte = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)

    def tut(s, zettel):
        merkt(fenster_laedt="laedt")  # die alte lädt eben noch ihr Fenster
        s.laufe(s=0.3)
        assert zettel.read_text() == "da" and not any("--- Start" in z["text"] for z in s.steuert.lines)
        zettel.unlink()  # das Hauptprogramm macht Platz ...
        s.laufe(s=0.3)
        assert not any("--- Start" in z["text"] for z in s.steuert.lines)
        app.save_app_state(configuration.data_folder() / "app.json", fenster_laedt=None)
        alte.communicate(b"\n")  # ... und die alte geht zu
        assert bereit(s) and s.laufe(lambda: s.w is not None and s.w.isVisible(), 10)  # wie immer, auch das Fenster
    nachfolger(tut, alte.pid)


def test_ruft_sie_niemand_geht_sie_wieder(nachfolger, monkeypatch):
    monkeypatch.setattr(app, "SWITCH_S", 0.1)
    monkeypatch.setattr(app, "CLOSING_S", 0.1)

    def tut(s, zettel):
        assert s.laufe(lambda: s.zu, 5) and not zettel.exists() and not any("--- Start" in z["text"] for z in s.steuert.lines)
    nachfolger(tut, os.getpid())


def test_haengt_die_alte_beim_schliessen_uebernimmt_die_neue_trotzdem():
    assert app.successor_step(False, True, 5.0, 1.0) == "warte" and app.successor_step(False, True, 99.0, app.CLOSING_S) == "los" and app.successor_step(False, False, 5.0, 0.0) == "los"
    assert app.successor_step(True, False, 1.0, 0.0) == "warte" and app.is_running(os.getpid()) and not app.is_running(2 ** 22 - 3)


# -- 3. Nichts geht nur im Menü oder im Fenster ------------------------------------------------------------------------------------------------------------
SELBST = {  # was man im Fenster tun kann -> womit er es selbst tut
    "auftrag": "sagen", "anhalten": "Stopp", "mikrofon": "Hör nur auf die Taste", "nochmal": "sagen", "einschalten": "", "neustart": "Starte dich neu", "anhoeren": "Lass mich andere Stimmen hören",
    "stimme_laden": "Lass mich andere Stimmen hören", "pegel": "", "taste_waehlen": "Sprechtaste", "rufprobe": "", "stopp_uebung": "", "verbinden": "Richte dein Claude-Abo ein", "pruefen": "Prüf dich",
    "bericht": "Zeig mir deinen Bericht", "protokoll_ordner": "Öffne deinen Protokollordner", "datei": "", "kopieren": "Kopiere dein Protokoll", "einrichten": "Richte dich neu ein",
    "erstprobe": "", "wunsch_weg": "", "addon": "", "reflex": ""}  # datei: Er ist aus, weil sie kaputt ist; erstprobe: für den, den er nicht hört; die letzten drei macht Claude mit `einstellung`, `addon` und `reflex`


def test_was_man_im_fenster_und_im_menue_klickt_kann_er_selbst():
    """Kommt dort etwas dazu, fällt es hier auf."""
    assert set(SELBST) == set(app_window.ACTIONS)
    saetze = settings_catalog.fixed_sentences()
    for satz in (s for s in SELBST.values() if s and s not in ("sagen", "Sprechtaste")):
        assert satz in saetze or understand(satz).kind not in ("frei", "leer"), satz
    einzelne = settings_catalog.without_sentence(True)
    for id_ in {app_window.to_core(i, "", "de")[0] for i in app_window.SHOWN_SETTINGS} - {app_window.AUTOSTART, settings_catalog.LISTENING}:  # jede Zeile der Einstellungen
        e = settings_catalog.SETTINGS_BY_ID[id_]
        assert e in einzelne or e.how[0] or e.tool_name or all(w.sentence[0] for w in e.choices), id_
    for satz in ("Starte immer mit Windows", "Starte nicht mehr mit Windows", "Debug-Modus an", "Zeig mir dein Fenster"):
        assert satz in saetze
    for de, en in settings_catalog.ACTIONS.items():
        assert (a := understand(de)).kind == understand(en).kind != "frei" and a.parts == understand(en).parts, de
        assert not only_real_key(a) and not only_with_key(a, False) or a.kind == "einrichtung", de  # nichts davon braucht bei ihm die Taste


@pytest.mark.parametrize("satz, was", [("Starte immer mit Windows", "autostart:an"), ("Debug-Modus an", "debug:an"), ("Zeig mir deinen Bericht", "bericht"), ("Kopiere deine Fehler", "kopieren:fehler"), ("Zeig mir dein Fenster", "fenster:start")])
def test_claude_loest_es_aus_und_die_app_tut_es(pc, gesendet, satz, was):  # noqa: F811
    d = pc()
    ruft(d, "mach das mal bitte bei dir", at.ruf("einstellung", was="satz", wert=satz))
    assert ("app", {"was": was}) in gesendet and d.everyday.offer is None and not karten(d)


def test_die_app_tut_was_er_sagte_und_meldet_ob_es_ging(spiele, monkeypatch):  # noqa: F811
    from test_app_anfang_ende import MELDET
    skripte = []
    monkeypatch.setattr(app, "write_ico", lambda ziel: ziel)
    monkeypatch.setattr(app, "launcher", lambda: "uvw.exe")
    monkeypatch.setattr(app, "powershell", lambda skript, zeitgrenze=30: skripte.append(skript) or type("R", (), {"stdout": "True", "stderr": "", "returncode": 0})())
    sagt = "".join(f"\nprint(ruf + 'app ' + {json.dumps(json.dumps({'was': w}))}, flush=True)" for w in ("autostart:an", "kopieren:alles", "fenster:zuletzt", "gibt es nicht"))

    def tut(s):
        assert bereit(s) and s.laufe(lambda: any(z.startswith("[app] sag") for z in s.gehoert()), 10)
        assert app_link.parse_message(next(z for z in s.gehoert() if z.startswith("[app] sag"))) == ("sag", {"satz": "eigene.autostart.an"}) and any("CreateShortcut" in x and "Startup" in x for x in skripte)
        assert s.app.ablage[0] and s.w.isVisible()
    spiele(tut, MELDET + sagt)


def test_was_keinen_satz_hat_stellt_er_mit_name_und_wert_um(pc):  # noqa: F811
    d = pc()
    assert "gilt" not in ruft(d, "nerv nicht mit dieser Haut um die Maus", einzeln("Haut um den Mauszeiger", "aus"), sagt="Ist weg.") and d.config.values["buehne"]["zeiger"] is False and d.voice.said[-1] == "Ist weg."
    ruft(d, "mach die Schrift mal riesig", einzeln("Schriftgrösse", "sehr gross"))
    assert d.config.values["buehne"]["schrift"] == 1.3
    assert "Möglich: Normal, Gross" in ruft(d, "Schrift auf lila", einzeln("Schriftgrösse", "lila")) and "gibt es nicht. Es gibt: " in ruft(d, "stell das Dings um", einzeln("Dings", "an"))


@pytest.mark.parametrize("name, neu, echte", [("Grenze je Tag", "50", False), ("Claude-Chats verbinden", "an", True)])
def test_was_mehr_erlaubt_oder_kostet_fragt_er_kurz(pc, name, neu, echte):  # noqa: F811
    d = pc()
    assert "fragt ihn gleich" in ruft(d, "mach das", einzeln(name, neu)) and f"Soll ich «{name}» auf {'an' if echte else '50.0'} stellen?" == d.voice.said[-1]
    e = settings_catalog.find(name)
    assert settings_catalog.current_value(e, d.config.values) == e.default and karten(d)  # der Knopf dazu steht da
    d.everyday.voice_done()
    sprich(d, "Ja", vor=0.01)
    assert (settings_catalog.current_value(e, d.config.values) != e.default) is not echte  # ein gewöhnliches Ja genügt; Chats verbinden braucht den Klick (Entscheid 4)
    if echte:
        karten(d)[-1]["tut"]("ja")
        assert settings_catalog.current_value(e, d.config.values) is True
    ruft(d, "und wieder zurück", einzeln("Grenze je Tag", "2"))
    assert d.config["kosten"]["je_tag"] == 2.0  # weniger braucht keine Frage


def test_nichts_davon_ist_ein_wort_im_text_der_ein_sie_braucht():
    assert not [k for k in texts.TEXTS if k.startswith(("eigene.", "einzeln.", "kon.app.wechselt")) and any(w in texts.TEXTS[k][0] for w in ("Ihnen", " Sie ", "Ihr "))]
