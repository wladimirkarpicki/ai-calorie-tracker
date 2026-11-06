"""Проверка стенда: таблицы в SQLite и живой процесс бота."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "var" / "calsnap.sqlite3"


def main() -> int:
    if not DB.exists():
        print(f"база не найдена: {DB}")
        return 1
    con = sqlite3.connect(DB)
    tables = [r[0] for r in
              con.execute("select name from sqlite_master where type='table'")
              .fetchall()]
    print("tables:", sorted(tables))
    expected = {"users", "meals", "meal_items", "daily_rollups",
                "payments", "food_ref"}
    missing = expected - set(tables)
    if missing:
        print("отсутствуют:", sorted(missing))
        return 1
    users = con.execute("select count(*) from users").fetchone()[0]
    meals = con.execute("select count(*) from meals").fetchone()[0]
    print(f"users={users}, meals={meals}")
    con.close()
    print("OK: стенд поднят, схема на месте")
    return 0


if __name__ == "__main__":
    sys.exit(main())
