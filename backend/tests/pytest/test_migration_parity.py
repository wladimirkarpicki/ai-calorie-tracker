"""Паритет схем: alembic upgrade head == Base.metadata.create_all.

Зачем: тесты строят схему из моделей (create_all), а прод и стенд идут
через alembic. Если миграция разойдётся с моделями, pytest этого не
видит, а на stand ловит IntegrityError (история 10.11.2026:
events.id был BigInteger). Тест сравнивает результат обоих путей на
чистой SQLite-БД: набор таблиц, колонки (имя/тип/null), PK, внешние
ключи и индексы (имя/уникальность/колонки).

Что проверяется дополнительно: у alembic ровно один head - линейная
цепочка ревизий, порядок определен (initial de5dfe480d10 ->
reminders 5b0219059e87 -> payments unique f7a3b21c9d04 ->
events b2c3d4e5f6a7).
"""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from calsnap.db.models import Base

REPO_ROOT = Path(__file__).resolve().parents[3]
BACKEND = REPO_ROOT / "backend"


def _alembic_env(db: Path) -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(BACKEND / "src")
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{db.as_posix()}"
    return env


def _run_alembic(args: list[str], db: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND,
        env=_alembic_env(db),
        capture_output=True,
        timeout=300,
    )


@pytest.fixture(scope="module")
def migrated_db(tmp_path_factory):
    """Чистая БД, схема создана через alembic upgrade head."""
    db = tmp_path_factory.mktemp("parity-migrated") / "schema.sqlite3"
    result = _run_alembic(["upgrade", "head"], db)
    assert result.returncode == 0, result.stderr.decode()[-2000:]
    return db


@pytest.fixture(scope="module")
async def createall_db(tmp_path_factory):
    """Чистая БД, схема создана через create_all (как в тестах)."""
    db = tmp_path_factory.mktemp("parity-createall") / "schema.sqlite3"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db.as_posix()}")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    finally:
        await engine.dispose()
    return db


def _snapshot(db: Path) -> dict[str, dict[str, object]]:
    """Структурный снимок схемы SQLite: таблицы -> колонки/FK/индексы."""
    con = sqlite3.connect(db)
    try:
        names = sorted(
            row[0]
            for row in con.execute(
                "select name from sqlite_master where type='table'"
            )
            if row[0] != "alembic_version"
        )
        snap: dict[str, dict[str, object]] = {}
        for name in names:
            columns = [
                (row[1], (row[2] or "").upper(), bool(row[3]), row[5])
                for row in con.execute(f'PRAGMA table_info("{name}")')
            ]
            foreign_keys = sorted(
                (row[2], row[3], row[4], row[6])
                for row in con.execute(f'PRAGMA foreign_key_list("{name}")')
            )
            indexes = []
            for row in con.execute(f'PRAGMA index_list("{name}")'):
                index_columns = sorted(
                    info[2]
                    for info in con.execute(f'PRAGMA index_info("{row[1]}")')
                    if info[2] is not None
                )
                indexes.append((row[1], bool(row[2]), tuple(index_columns)))
            snap[name] = {
                "columns": columns,
                "foreign_keys": foreign_keys,
                "indexes": sorted(indexes),
            }
        return snap
    finally:
        con.close()


def _diff(migrated: dict, created: dict) -> list[str]:
    lines: list[str] = []
    for table in sorted(set(migrated) | set(created)):
        if table not in migrated:
            lines.append(f"- таблица {table}: только в create_all")
            continue
        if table not in created:
            lines.append(f"+ таблица {table}: только в alembic upgrade head")
            continue
        for key in ("columns", "foreign_keys", "indexes"):
            left = set(migrated[table][key])
            right = set(created[table][key])
            for item in sorted(left - right, key=repr):
                lines.append(
                    f"+ {table}.{key}: только в alembic upgrade head: {item!r}")
            for item in sorted(right - left, key=repr):
                lines.append(
                    f"- {table}.{key}: только в create_all: {item!r}")
    return lines


def test_upgrade_head_matches_create_all(migrated_db, createall_db):
    """Схема после upgrade head эквивалентна схеме из create_all."""
    migrated = _snapshot(migrated_db)
    created = _snapshot(createall_db)
    assert migrated.keys() == created.keys(), (
        f"tables differ: only-alembic="
        f"{sorted(migrated.keys() - created.keys())}, "
        f"only-create_all={sorted(created.keys() - migrated.keys())}")
    diff = _diff(migrated, created)
    assert not diff, "схемы разошлись:\n" + "\n".join(diff)


def test_single_linear_head(tmp_path_factory):
    """Ровно один head: цепочка ревизий линейная, порядок однозначен."""
    db = tmp_path_factory.mktemp("parity-heads") / "empty.sqlite3"
    result = _run_alembic(["heads"], db)
    assert result.returncode == 0, result.stderr.decode()[-2000:]
    heads = [line.split()[0] for line in
             result.stdout.decode().splitlines() if line.strip()]
    assert heads == ["b2c3d4e5f6a7"], (
        f"ожидался единственный head b2c3d4e5f6a7, получено: {heads}")
