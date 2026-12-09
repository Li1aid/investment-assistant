"""Seed the demo database with the fictional portfolio in app/demo.py.

Idempotent: does nothing once the demo database has holdings. The app
also runs this on startup in demo mode, so this script is only needed to
prepare the file ahead of time.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import demo
from app.db import get_db_path, init_schema


if __name__ == "__main__":
    init_schema()
    demo.seed()
    print(f"[ok] demo data ready -> {get_db_path()}")
