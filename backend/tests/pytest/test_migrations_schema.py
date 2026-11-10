"""Регресс: миграции дают рабочую схему, а не только таблицы.

Почему тест есть: 10.11.2026 живой стенд поймал IntegrityError
"NOT NULL constraint failed: events.id" — в миграции PK был BigInteger,
на SQLite это не rowid; pytest этого не видел, потому что тесты строят
схему из модели (create_all), а прод/стенд идут через alembic. Баг
того же класса уже убивал meals.id в round 5.

Тест прогоняет alembic upgrade head на чистой файловой БД во временном
каталоге и делает INSERT-пробу в events (самую новую таблицу).
"""

from __future__ import annotations

import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND = REPO_ROOT / "backend"


@pytest.fixture(scope="module")
def migrated_db(tmp_path_factory):
    db = tmp_path_factory.mktemp("mig") / "schema.sqlite3"
    import os

    env = dict(os.environ)
    env["PYTHONPATH"] = str(BACKEND / "src")
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{db.as_posix()}"
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND, env=env, capture_output=True, timeout=300)
    assert result.returncode == 0, result.stderr.decode()[-500:]
    return db


def test_events_table_accepts_insert(migrated_db):
    """PK событий должен быть rowid-совместим (Integer, не BigInteger)."""
    con = sqlite3.connect(migrated_db)
    try:
        cols = [r[1] for r in con.execute("PRAGMA table_info(events)")]
        assert cols == ["id", "user_id", "name", "meta", "ts"]
        con.execute("PRAGMA foreign_keys=ON")
        con.execute(
            "insert into users (id, lang, tz, created_at, tariff, "
            "reminders_enabled, reminder_time, is_blocked) "
            "values (999002, 'ru', 'UTC', '2026-01-01 00:00:00', "
            "'free', 0, '12:00', 0)")
        con.execute(
            "insert into events (user_id, name, meta, ts) "
            "values (999002, 'start', null, '2026-01-01 00:00:01')")
        row = con.execute(
            "select id, user_id, name from events").fetchone()
        assert row[0] == 1          # автоинкремент сработал
        assert row[1] == 999002
        assert row[2] == "start"
    finally:
        con.close()
