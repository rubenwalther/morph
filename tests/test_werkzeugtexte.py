"""Was Claude über seine Werkzeuge liest, muss auch bei ihm ankommen."""
from morph.brain import tool_service
from morph.tools import tool_list


def test_keine_beschreibung_ist_laenger_als_claude_code_sie_weitergibt():
    """Den Rest schneidet er still ab: So fehlte Claude lange mehr als die Hälfte der Anleitung zum Zeichnen. Was im Schema steht, kommt ganz an."""
    liste = {w["name"]: w for w in tool_service.tool_descriptions()}
    assert not {n: len(w["description"]) for n, w in liste.items() if len(w["description"]) > tool_list.MCP_MAX}
    felder = liste["zeichne"]["inputSchema"]["properties"]["formen"]["items"]["properties"]
    ganz = liste["zeichne"]["description"] + "".join(f.get("description", "") for f in felder.values())
    for zeile in tool_list.BOARD_TEXT.split("\n")[1:]:
        assert zeile.removeprefix("- ") in ganz, zeile[:60]  # nichts ging beim Verteilen verloren


def test_das_gilt_auch_fuer_werkzeuge_die_nur_manchmal_dabei_sind():
    """Zuschauen, Reflexe, Papier und andere hängen an Schaltern: Jedes Werkzeug, das irgendein Modul anbietet, mit den vollen Namen, unter denen Claude es ruft."""
    import importlib
    from pathlib import Path

    from morph.reflex import everyday_reflexes, reflexes
    alle = {("reflex", "beide Arten"): everyday_reflexes.tool(reflexes.TOOL)}
    for datei in sorted(Path(tool_service.__file__).parent.parent.rglob("*.py")):
        try:
            modul = importlib.import_module(".".join(datei.relative_to(Path(tool_service.__file__).parent.parent.parent).with_suffix("").parts))
        except Exception:  # noqa: BLE001  was es nur unter Windows gibt
            continue
        for name, wert in list(vars(modul).items()):
            for w in wert if isinstance(wert, (list, tuple)) else (wert,):
                if isinstance(w, dict) and isinstance(w.get("description"), str) and "input_schema" in w:
                    alle[(w.get("name"), f"{datei.stem}.{name}")] = w
    assert len(alle) > 30 and not {k: n for k, w in alle.items() if (n := len(tool_service.full_names(w["description"]))) > tool_list.MCP_MAX}
