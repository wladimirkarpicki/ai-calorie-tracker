"""Проверка миграции: таблица events и её индексы на месте."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "var" / "mig4.sqlite3"


def main() -> int:
    if not DB.exists():
        print("mig4.sqlite3 не найден - сначала alembic upgrade head")
        return 2
    con = sqlite3.connect(DB)
    tables = sorted(r[0] for r in con.execute(
        "select name from sqlite_master where type='table'"))
    print("tables:", tables)
    if "events" not in tables:
        print("FAIL: events table missing")
        return 1
    cols = [r[1] for r in con.execute("PRAGMA table_info(events)")]
    idx = [r[1] for r in con.execute("PRAGMA index_list(events)")]
    print("events cols:", cols)
    print("events idx:", idx)
    ok = (cols == ["id", "user_id", "name", "meta", "ts"]
          and "ix_events_user_name" in idx)
    print("OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
