"""Was Claude über seine Werkzeuge liest, muss auch bei ihm ankommen."""
from dirigent import mcp_dienst, werkzeuge


def test_keine_beschreibung_ist_laenger_als_claude_code_sie_weitergibt():
    """Den Rest schneidet er still ab: So fehlte Claude lange mehr als die Hälfte der Anleitung zum Zeichnen. Was im Schema steht, kommt ganz an."""
    liste = {w["name"]: w for w in mcp_dienst.werkzeugliste()}
    assert not {n: len(w["description"]) for n, w in liste.items() if len(w["description"]) > werkzeuge.MCP_MAX}
    felder = liste["zeichne"]["inputSchema"]["properties"]["formen"]["items"]["properties"]
    ganz = liste["zeichne"]["description"] + "".join(f.get("description", "") for f in felder.values())
    for zeile in werkzeuge.TAFEL_TEXT.split("\n")[1:]:
        assert zeile.removeprefix("- ") in ganz, zeile[:60]  # nichts ging beim Verteilen verloren


def test_das_gilt_auch_fuer_werkzeuge_die_nur_manchmal_dabei_sind():
    """Zuschauen, Reflexe, Papier und andere hängen an Schaltern: Jedes Werkzeug, das irgendein Modul anbietet, mit den vollen Namen, unter denen Claude es ruft."""
    import importlib
    from pathlib import Path

    from dirigent import reflexalltag, reflexe
    alle = {("reflex", "beide Arten"): reflexalltag.werkzeug(reflexe.WERKZEUG)}
    for datei in sorted(Path(mcp_dienst.__file__).parent.glob("*.py")):
        try:
            modul = importlib.import_module(f"dirigent.{datei.stem}")
        except Exception:  # noqa: BLE001  was es nur unter Windows gibt
            continue
        for name, wert in list(vars(modul).items()):
            for w in wert if isinstance(wert, (list, tuple)) else (wert,):
                if isinstance(w, dict) and isinstance(w.get("description"), str) and "input_schema" in w:
                    alle[(w.get("name"), f"{datei.stem}.{name}")] = w
    assert len(alle) > 30 and not {k: n for k, w in alle.items() if (n := len(mcp_dienst.volle_namen(w["description"]))) > werkzeuge.MCP_MAX}
