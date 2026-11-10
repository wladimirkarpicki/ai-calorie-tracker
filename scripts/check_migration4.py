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
    # INSERT-проба: ловит BigInteger-PK класс (не rowid на SQLite),
    # который тесты на create_all не видят.
    con.execute("PRAGMA foreign_keys=ON")
    user_cols = [r[1] for r in con.execute("PRAGMA table_info(users)")]
    if "id" not in user_cols:
        print("FAIL: users table missing")
        return 1
    con.execute("insert into users (id, lang, tz, created_at, tariff, "
                "reminders_enabled, reminder_time, is_blocked) "
                "values (999001, 'ru', 'UTC', '2026-01-01 00:00:00', "
                "'free', 0, '12:00', 0)")
    con.execute("insert into events (user_id, name, meta, ts) "
                "values (999001, 'start', null, '2026-01-01 00:00:01')")
    row = con.execute("select id, user_id, name from events").fetchone()
    print("events insert probe ->", row)
    con.execute("delete from events")
    con.execute("delete from users where id = 999001")
    con.commit()
    con.close()
    ok = (cols == ["id", "user_id", "name", "meta", "ts"]
          and "ix_events_user_name" in idx and row is not None)
    print("OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
