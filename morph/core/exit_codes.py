"""The exit codes by which the app knows why Morph ended."""

from __future__ import annotations

from ..app import installation

# "Shut yourself down" / "End everything": the exit code of the process, by which the app knows that
# the end was wanted (no restart)
EXIT_MORPH, EXIT_ALL = 10, 11
EXIT_RESTART = 14  # "Restart yourself": the app starts it again at once
# 12: the setup is missing, the app asks instead of starting again
EXIT_SETUP = installation.EXIT_SETUP
# 13: cannot run here (microphone, administrator), the app shows the reason and stays off
EXIT_REASON = installation.EXIT_REASON
