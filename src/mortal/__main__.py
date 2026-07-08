"""Enable `python -m mortal` (used by the Homebrew wrapper and hook PATH-fallback)."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
