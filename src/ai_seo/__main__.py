"""Module entrypoint for ``python -m ai_seo``."""

from __future__ import annotations

import sys

from ai_seo.cli import main

if __name__ == "__main__":
    sys.exit(main())
