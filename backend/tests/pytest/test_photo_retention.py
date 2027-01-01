"""Тесты удаления фото: ссылка снимается сразу после анализа."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.core.digest import parse_digest
from calsnap.db.models import Base, Meal
from calsnap.db.repository import Repository

GOLD = {"dish": "Омлет", "total_grams": 200, "confidence": 0.8,
        "items": [{"name": "омлет", "grams": 200, "confidence": 0.8}],
        "range_pct": 10}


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
async def test_photo_dropped_immediately_by_default(repo):
    """По умолчанию ссылка на фото не сохраняется вовсе."""
    digest = parse_digest(GOLD)
    await repo.save_meal_from_digest(1, digest, "test:free",
                                     photo_file_id="FILE_ID_123",
                                     photo_ttl_hours=0,
                                     drop_photo_immediately=True)
    await repo.session.commit()
    user = await repo.get_or_create_user(1)
    meals = await repo._day_meals(user, repo._today(user))
    assert meals[0].photo_file_id is None


@pytest.mark.asyncio
async def test_photo_kept_when_ttl_configured(repo):
    digest = parse_digest(GOLD)
    await repo.save_meal_from_digest(1, digest, "test:free",
                                     photo_file_id="FILE_ID_123",
                                     photo_ttl_hours=24,
                                     drop_photo_immediately=False)
    await repo.session.commit()
    user = await repo.get_or_create_user(1)
    meals = await repo._day_meals(user, repo._today(user))
    assert meals[0].photo_file_id == "FILE_ID_123"


@pytest.mark.asyncio
async def test_purge_removes_expired_links(repo):
    digest = parse_digest(GOLD)
    await repo.save_meal_from_digest(2, digest, "test:free",
                                     photo_file_id="FILE_ID_9",
                                     photo_ttl_hours=24,
                                     drop_photo_immediately=False)
    await repo.session.commit()
    purged = await repo.purge_expired_photos()
    await repo.session.commit()
    assert purged >= 1, "просроченная ссылка должна сниматься"
    user = await repo.get_or_create_user(2)
    meals = await repo._day_meals(user, repo._today(user))
    assert meals[0].photo_file_id is None


@pytest.fixture()
async def factory_with_photo():
    """Фабрика сессий, как в worker-е, и один приём со ссылкой на фото."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        await Repository(session).save_meal_from_digest(
            3, parse_digest(GOLD), "test:free", photo_file_id="FILE_ID_3",
            photo_ttl_hours=24, drop_photo_immediately=False)
        await session.commit()
    yield factory
    await engine.dispose()


async def _photo_links(factory) -> list:
    async with factory() as session:
        return list((await session.execute(
            select(Meal.photo_file_id))).scalars().all())


@pytest.mark.asyncio
async def test_reconcile_job_purges_photos(factory_with_photo):
    """Cron-задание чистит фото через обычную фабрику сессий."""
    from calsnap.worker_main import reconcile_job

    stats = await reconcile_job({"factory": factory_with_photo})
    assert stats["photos_purged"] == 1
    assert await _photo_links(factory_with_photo) == [None]


@pytest.mark.asyncio
async def test_reconcile_loop_purges_photos(factory_with_photo, monkeypatch):
    """Фоновый цикл чистит фото, а не глотает ошибку в warning."""
    from calsnap.payments import reconcile

    async def stop_after_first_pass(_seconds):
        raise asyncio.CancelledError

    monkeypatch.setattr(reconcile.asyncio, "sleep", stop_after_first_pass)
    with pytest.raises(asyncio.CancelledError):
        await reconcile.reconcile_loop(factory_with_photo)
    assert await _photo_links(factory_with_photo) == [None]
