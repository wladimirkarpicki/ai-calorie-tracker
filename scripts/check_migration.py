"""Проверка миграции: upgrade head -> таблицы -> downgrade -> чисто."""

from __future__ import annotations

import subprocess
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "var" / "migration-test.sqlite3"
BACKEND = ROOT / "backend"


def tables() -> list[str]:
    if not DB.exists():
        return []
    con = sqlite3.connect(DB)
    names = sorted(r[0] for r in
                   con.execute("select name from sqlite_master where type='table'"))
    con.close()
    return names


def run(args: list[str]) -> str:
    result = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND, capture_output=True, text=True,
        env={**__import__("os").environ,
             "PYTHONPATH": str(BACKEND / "src"),
             "DATABASE_URL": f"sqlite+aiosqlite:///{DB.as_posix()}"},
    )
    return (result.stdout + result.stderr)[-400:]


def main() -> int:
    DB.unlink(missing_ok=True)

    out = run(["upgrade", "head"])
    after_upgrade = tables()
    print("upgrade:", out.strip().splitlines()[-1] if out.strip() else "")
    print("tables:", after_upgrade)

    out = run(["downgrade", "base"])
    after_downgrade = [
        t for t in tables() if not t.startswith("alembic_")
    ]
    print("downgrade:", out.strip().splitlines()[-1] if out.strip() else "")
    print("tables after downgrade (без alembic_version):", after_downgrade)

    expected = {"users", "meals", "meal_items", "daily_rollups",
                "payments", "food_ref"}
    ok = True
    if set(after_upgrade) != expected | {"alembic_version"}:
        print("MISMATCH после upgrade:", sorted(set(after_upgrade) ^
              (expected | {"alembic_version"})))
        ok = False
    if after_downgrade:
        print("MISMATCH после downgrade:", after_downgrade)
        ok = False
    print("OK: миграция применяется и откатывается" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
