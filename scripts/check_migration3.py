"""Проверка миграции: уникальный индекс provider_charge_id на месте."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "var" / "mig3.sqlite3"


def main() -> int:
    if not DB.exists():
        print("mig3.sqlite3 не найден - сначала alembic upgrade head")
        return 2
    con = sqlite3.connect(DB)
    idx = [r[1] for r in con.execute("PRAGMA index_list(payments)")]
    ok = "uq_payments_provider_charge_id" in idx
    cols = [r[1] for r in con.execute("PRAGMA index_info(uq_payments_provider_charge_id)")] \
        if ok else []
    print("payments indexes:", idx)
    print("unique charge index present:", ok, "cols:", cols)
    print("OK" if ok and cols == ["provider_charge_id"] else "FAIL")
    return 0 if ok and cols == ["provider_charge_id"] else 1


if __name__ == "__main__":
    sys.exit(main())
