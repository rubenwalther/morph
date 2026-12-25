"""Mehr von selbst: "Öffne mir das Video" heisst öffnen, abspielen und gross machen.

Ein Schalter ([versuche] von_selbst), öffentlich aus. Er ändert nur, was Claude mit dem Auftrag liest, darum gilt er ab dem nächsten Satz, und ausgeschaltet wird diese Datei nie geladen. Erlaubt ist
damit nichts Neues: Jeder Handgriff geht weiter durch den Pförtner, und was eine Karte braucht, soll Claude so gar nicht erst beginnen.
"""

TEXT = ("Denken Sie einen Schritt weiter: Tun Sie gleich alles, was er mit diesem Satz offensichtlich erreichen will, nicht nur das Genannte. «Öffne das Video» heisst: öffnen, es läuft, und es füllt den Bildschirm "
        "(nach dem Klick `warte_bis` seite, dann Taste f; läuft es schon oder steht es schon gross, nichts mehr drücken). «Öffne die Playlist»: Sie spielt. «Such mir die Rechnung»: Sie ist offen. "
        "Nur, was mit einem Handgriff wieder weg ist und niemanden sonst betrifft: dafür nie etwas senden, bestellen, löschen, installieren, herunterladen, anmelden oder in sein Dokument schreiben. Auch nichts beginnen, was seine Zeit oder Stimme braucht (üben, abfragen, eine Lektion): Das fragen Sie in einem Satz. "
        "Sagt er «nur» oder nennt er genau, was er will, bleibt es dabei. Kein Wort darüber und keine Rückfrage; der Schlusssatz ist so kurz wie sonst.")


class VonSelbst:
    def text(self) -> str:
        """Für Claude, mit jedem Auftrag (werkzeuge.wissen_text)."""
        return TEXT
