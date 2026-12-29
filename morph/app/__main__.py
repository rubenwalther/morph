"""`python -m morph.app`: the app in the taskbar. Shortcuts and older versions use it."""

import sys

from .app import main

if __name__ == "__main__":
    sys.exit(main())
