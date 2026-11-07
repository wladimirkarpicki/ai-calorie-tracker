"""Тесты удаления фото: ссылка снимается сразу после анализа."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.core.digest import parse_digest
from calsnap.db.models import Base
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
    meals = await repo._day_meals(await repo.get_or_create_user(1),
                                  _today())
    assert meals[0].photo_file_id is None


@pytest.mark.asyncio
async def test_photo_kept_when_ttl_configured(repo):
    digest = parse_digest(GOLD)
    await repo.save_meal_from_digest(1, digest, "test:free",
                                     photo_file_id="FILE_ID_123",
                                     photo_ttl_hours=24,
                                     drop_photo_immediately=False)
    await repo.session.commit()
    meals = await repo._day_meals(await repo.get_or_create_user(1),
                                  _today())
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
    meals = await repo._day_meals(await repo.get_or_create_user(2),
                                  _today())
    assert meals[0].photo_file_id is None


def _today():
    from datetime import date
    return date.today()
