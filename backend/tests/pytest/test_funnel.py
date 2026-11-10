"""Воронка продукта (issue #11, docs/24): события и сводка.

Спор "бот vs приложение" решается цифрами: /start, конец онбординга,
первый приём, платный, возвраты D1/D7. Здесь - юниты на лог и сводку
без сети и без бота.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.core.digest import Digest, DigestItem
from calsnap.db.models import Base, Event
from calsnap.db.repository import Repository

DIGEST = Digest(dish="плов", total_grams=300.0, confidence=0.8,
                items=(DigestItem(name="плов", grams=300.0, confidence=0.8),))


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
async def test_log_event_and_summary_counts(repo):
    await repo.log_event(1, "start")
    await repo.log_event(1, "onboarding_complete")
    await repo.log_event(2, "start")
    await repo.session.commit()
    summary = await repo.funnel_summary()
    assert summary["users"] == 0          # пользователи не созданы эмиссией
    assert summary["started"] == 2
    assert summary["onboarded"] == 1
    assert summary["first_meal"] == 0
    assert summary["paid"] == 0


@pytest.mark.asyncio
async def test_first_meal_event_fires_once(repo):
    await repo.save_meal_from_digest(1, DIGEST, "test")
    await repo.save_meal_from_digest(1, DIGEST, "test")
    await repo.session.commit()
    rows = (await repo.session.execute(
        __import__("sqlalchemy").select(Event).where(Event.name == "first_meal")
    )).scalars().all()
    assert len(rows) == 1                  # второй приём событием не является


@pytest.mark.asyncio
async def test_d1_d7_returns_from_start_timestamps(repo):
    now = datetime.now(UTC)
    # пользователь 1: старт и возврат на следующий день
    repo.session.add(Event(user_id=1, name="start", ts=now - timedelta(days=3)))
    repo.session.add(Event(user_id=1, name="start", ts=now - timedelta(days=1)))
    # пользователь 2: только старт сегодня
    repo.session.add(Event(user_id=2, name="start", ts=now))
    await repo.session.commit()
    summary = await repo.funnel_summary()
    assert summary["started"] == 2
    assert summary["d1_returned"] == 1     # вернулся спустя 24ч
    assert summary["d7_returned"] == 0     # и никто спустя 7 суток
    # окно 30 дней; событие старше окна не считается
    repo.session.add(Event(user_id=3, name="start", ts=now - timedelta(days=40)))
    await repo.session.commit()
    assert (await repo.funnel_summary())["started"] == 2


@pytest.mark.asyncio
async def test_funnel_summary_empty(repo):
    summary = await repo.funnel_summary()
    assert summary["users"] == 0
    assert summary["started"] == 0
    assert summary["d1_returned"] == 0
