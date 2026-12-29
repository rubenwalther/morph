"""`python -m dirigent ...` does what `python -m morph ...` does."""

import sys

from morph.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
