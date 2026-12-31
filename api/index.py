"""Vercel function for the closed preview: the demo app (sample data, SQLite)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend" / "src"))

from calsnap.api.demo import app  # noqa: E402

__all__ = ["app"]
