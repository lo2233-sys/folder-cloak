"""PyInstaller single-file entrypoint for the Folder Cloak Sidecar binary."""

from __future__ import annotations

import sys

from engine.cli import main

if __name__ == "__main__":
    sys.exit(main())
