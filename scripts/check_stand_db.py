"""Проверка схемы dev-стенда: все колонки и таблицы на месте."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "var" / "calsnap.sqlite3"


def main() -> int:
    if not DB.exists():
        print("БД не найдена:", DB)
        return 2
    con = sqlite3.connect(DB)
    users_cols = [r[1] for r in con.execute("PRAGMA table_info(users)")]
    pay_cols = [r[1] for r in con.execute("PRAGMA table_info(payments)")]
    tables = sorted(r[0] for r in con.execute(
        "select name from sqlite_master where type='table'"))
    need_users = {"reminders_enabled", "reminder_time", "norm_kcal"}
    need_pay = {"memo", "chain_wallet", "chain_amount_units"}
    missing_u = sorted(need_users - set(users_cols))
    missing_p = sorted(need_pay - set(pay_cols))
    print("users columns:", len(users_cols), "missing:", missing_u or "none")
    print("payments columns:", len(pay_cols), "missing:", missing_p or "none")
    print("tables:", tables)
    ok = not missing_u and not missing_p and len(tables) >= 8
    print("OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
