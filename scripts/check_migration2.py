"""Проверка миграции: все колонки напоминаний и платежей на месте."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "var" / "mig2.sqlite3"


def main() -> int:
    if not DB.exists():
        print("mig2.sqlite3 не найден - сначала alembic upgrade head")
        return 2
    con = sqlite3.connect(DB)
    cols = [r[1] for r in con.execute("PRAGMA table_info(users)")]
    need = ["reminders_enabled", "reminder_time", "reminder_sent_at"]
    missing = [c for c in need if c not in cols]
    pay_cols = [r[1] for r in con.execute("PRAGMA table_info(payments)")]
    pay_need = ["memo", "chain_wallet", "chain_amount_units"]
    pay_missing = [c for c in pay_need if c not in pay_cols]
    tables = sorted(r[0] for r in con.execute(
        "select name from sqlite_master where type='table'"))
    print("users cols missing:", missing or "none")
    print("payments cols missing:", pay_missing or "none")
    print("tables:", tables)
    ok = not missing and not pay_missing and "alembic_version" in tables
    print("OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
