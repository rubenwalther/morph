"""Ein feiner, ruhiger Rand um den Bildschirm, solange der Videomodus läuft: So sieht man, dass die Figur gerade mit aufgenommen wird.

Er gehört nur dem, der davor sitzt. Er ist von jeder Aufnahme ausgenommen: Im Video steht er nicht, und auf den Bildern für Claude fehlt er von selbst, es muss also nichts ersetzt werden
(darunter.py) und nichts blinzelt. Darum sind es vier schmale eigene Fenster und keine Linie auf der Seite der Bühne: Die ist im Videomodus ja gerade zu sehen.
Sie nehmen nie einen Klick an. Lässt sich eines nicht ausnehmen oder nicht durchklickbar halten, ist der ganze Rand weg: lieber kein Rand als einer im Video oder im Weg.

Gerufen aus dem Prozess der Bühne (buehne.haupt). UNTER WINDOWS NOCH NIE GELAUFEN; "Prüf dich" sagt es (Prüfung video).
"""
from __future__ import annotations

FARBE, DICK = "#4fc4b2", 2  # Mint, etwas ruhiger als das Licht der Figur: zu sehen auf Weiss und auf Schwarz; echte Pixel
AUSGENOMMEN = 0x11  # WDA_EXCLUDEFROMCAPTURE


def streifen(links: int, oben: int, breite: int, hoehe: int, dick: int = DICK) -> list[tuple[int, int, int, int]]:
    """Vier Streifen (links, oben, breite, hoehe) ganz aussen auf diesem Bildschirm. Sie überlappen sich nicht, sonst wären die Ecken dunkler."""
    innen = hoehe - 2 * dick
    return [(links, oben, breite, dick), (links, oben + hoehe - dick, breite, dick), (links, oben + dick, dick, innen), (links + breite - dick, oben + dick, dick, innen)]


class Aufnahmerand:
    """baue() -> ein leeres, rahmenloses Fenster (Qt); user32: Windows; durchklickbar(user32, hwnd) -> "", "wieder" oder "nein" (bedienung.halte_durchklickbar)."""

    def __init__(self, baue, user32, durchklickbar):
        self.baue, self.user32, self.durchklickbar = baue, user32, durchklickbar
        self.fenster: list = []
        self.steht = self.gescheitert = False

    def stelle(self, schirm: tuple[int, int, int, int] | None) -> bool:
        """Um diesen Bildschirm (links, oben, breite, hoehe in echten Pixeln); None: weg. Gibt, ob er jetzt steht."""
        if schirm is None or self.gescheitert:
            return self._weg()
        try:
            while len(self.fenster) < 4:
                self.fenster.append(self.baue())
            for f, (l, o, b, h) in zip(self.fenster, streifen(*schirm)):
                hwnd = int(f.winId())
                if not self.user32.SetWindowDisplayAffinity(hwnd, AUSGENOMMEN) or self.durchklickbar(self.user32, hwnd) == "nein":  # beides, bevor man es sieht
                    raise OSError("nicht ausgenommen")
                f.show()
                if not self.user32.SetWindowDisplayAffinity(hwnd, AUSGENOMMEN):  # Qt kann das Fenster beim Zeigen neu bauen
                    raise OSError("nicht ausgenommen")
                self.user32.SetWindowPos(hwnd, -1, l, o, b, h, 0x0050)  # NOACTIVATE, SHOWWINDOW
        except Exception:  # noqa: BLE001  er ist Schmuck: Daran hängt weder die Bühne noch der Videomodus
            self.gescheitert = True
            return self._weg()
        self.steht = True
        return True

    def pruefe(self) -> None:
        """Bei jedem Blick auf die Maus: Nähme er sie an, liesse sich am Rand nichts mehr anklicken, etwa das Kreuz eines grossen Fensters."""
        if self.steht and any(self.durchklickbar(self.user32, int(f.winId())) == "nein" for f in self.fenster):
            self.gescheitert = True
            self._weg()

    def _weg(self) -> bool:
        self.steht = False
        for f in self.fenster:
            f.hide()
        return False
