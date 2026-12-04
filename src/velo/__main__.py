"""Point d'entrée pour `python -m velo`."""

import sys

from .cli import main

sys.exit(main())
