"""Локальный день пользователя как база недели и окна веса.

Баги класса QA-fix 07.11, найденные красным CI 10.11 (UTC): недельный
отчёт и окно веса считали от серверной даты, поэтому при часовом поясе
восточнее UTC приёмы 00:00-03:00 по местному "пропадали" из отчёта.
Инвариант: неделя/окно/запись веса строятся от _today(user).

Детерминированность: тест детерминирован при сервере в том же дне, что
и пользователь; для зон +14/-12 ловит расхождение в 16/24 часов (CI в
UTC поэтому поймает регрессию за паду дней запусков).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.core.digest import parse_digest
from calsnap.db.models import Base, Weight
from calsnap.db.repository import Repository

GOLD = {"dish": "Плов", "total_grams": 320, "confidence": 0.7,
        "items": [{"name": "рис", "grams": 200, "confidence": 0.8}],
        "range_pct": 15}


@pytest.fixture()
async def repo():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield Repository(session)
    await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("tz", ["Pacific/Kiritimati", "Etc/GMT+12",
                                "Europe/Berlin"])
async def test_week_windows_follow_user_local_day(repo, tz):
    user_id = 40 + abs(hash(tz)) % 100
    user = await repo.get_or_create_user(user_id, tz=tz)
    local_today = repo._today(user)
    await repo.save_meal_from_digest(user_id, parse_digest(GOLD), "test")
    await repo.session.commit()
    payload = await repo.weekly_payload(user_id, "ru")
    expected = [(local_today - timedelta(days=i)).isoformat()
                for i in range(6, -1, -1)]
    assert payload["week"] == expected
    assert payload["days_full"] == 1


@pytest.mark.asyncio
async def test_add_weight_keys_by_user_local_day(repo):
    user = await repo.get_or_create_user(55, tz="Asia/Tokyo")
    local_today = repo._today(user)
    await repo.add_weight(55, 81.5)
    row = await repo.session.get(Weight, (55, local_today))
    assert row is not None, "вес должен лечь в локальный день пользователя"
    points = await repo.weight_points(55)
    assert [p.day for p in points] == [local_today]
    payload = await repo.weight_trend_payload(55, "ru")
    assert payload["last_kg"] == 81.5


@pytest.mark.asyncio
async def test_weight_window_boundary_is_local(repo):
    user = await repo.get_or_create_user(56, tz="Asia/Tokyo")
    local_today = repo._today(user)
    now = datetime.now(UTC)
    repo.session.add(Weight(user_id=56, day=local_today - timedelta(days=30),
                            kg=Decimal("80.0"), measured_at=now))
    repo.session.add(Weight(user_id=56, day=local_today - timedelta(days=31),
                            kg=Decimal("80.0"), measured_at=now))
    await repo.session.flush()
    points = await repo.weight_points(56, days=30)
    assert len(points) == 1                       # ровно 30 дней окна
    assert points[0].day == local_today - timedelta(days=30)
