"""Doing more by itself: "Öffne mir das Video" means open it, play it and make it large.

A switch ([versuche] von_selbst), off in the public version. It only changes what Claude reads with
the task, so it takes effect with the next sentence; while it is off this file is never loaded. It
allows nothing new: every action still goes through the gatekeeper, and Claude should not even start
anything that needs a card.
"""

TEXT = (
    "Denken Sie einen Schritt weiter: Tun Sie gleich alles, was er mit diesem Satz offensichtlich "
    "erreichen will, nicht nur das Genannte. «Öffne das Video» heisst: öffnen, es läuft, und es "
    "füllt den Bildschirm "
    "(nach dem Klick `warte_bis` seite, dann Taste f; läuft es schon oder steht es schon gross, "
    "nichts mehr drücken). «Öffne die Playlist»: Sie spielt. «Such mir die Rechnung»: Sie ist "
    "offen. "
    "Nur, was mit einem Handgriff wieder weg ist und niemanden sonst betrifft: dafür nie etwas "
    "senden, bestellen, löschen, installieren, herunterladen, anmelden oder in sein Dokument "
    "schreiben. Auch nichts beginnen, was seine Zeit oder Stimme braucht (üben, abfragen, eine "
    "Lektion): Das fragen Sie in einem Satz. "
    "Sagt er «nur» oder nennt er genau, was er will, bleibt es dabei. Kein Wort darüber und keine "
    "Rückfrage; der Schlusssatz ist so kurz wie sonst."
)


class OneStepFurther:
    def text(self) -> str:
        """For Claude, with every task (toolbox.knowledge_text)."""
        return TEXT
