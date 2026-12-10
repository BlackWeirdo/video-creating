"""CLI entry point for Video Creator (desktop pywebview window or headless server)."""
from __future__ import annotations

import os
import sys

from videocreator.desktop.cli import main

if __name__ == "__main__":
    rc = main()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(rc)
