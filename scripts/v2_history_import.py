#!/usr/bin/env python3
"""Launcher for `internpilot.cli.history_import` (InternPilot 2.0). Run with --help for usage; see docs/v2/06_OPERATIONS.md."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agents" / "src"))

if __name__ == "__main__":
    from internpilot.cli.history_import import main

    raise SystemExit(main(root=ROOT))
