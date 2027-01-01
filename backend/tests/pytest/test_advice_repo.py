"""Тест дневных рекомендаций через репозиторий (SQLite)."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.core.digest import parse_digest
from calsnap.db.models import Base
from calsnap.db.repository import Repository

GOOD_DIGEST = {
    "dish": "Плов с курицей",
    "total_grams": 320,
    "confidence": 0.72,
    "items": [{"name": "рис отварной", "grams": 180, "confidence": 0.8}],
    "range_pct": 15,
}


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
async def test_advice_empty_day(repo):
    await repo.set_profile(31, sex="male", age=30, height_cm=180,
                           weight_kg=80, activity="sedentary",
                           goal="weight_loss", birth_year=date.today().year - 30)
    payload = await repo.advice_payload(31, "ru")
    codes = [a["code"] for a in payload["advice"]]
    assert "empty_day" in codes


@pytest.mark.asyncio
async def test_advice_after_meal(repo):
    await repo.set_profile(32, sex="female", age=35, height_cm=165,
                           weight_kg=65, activity="light",
                           goal="maintain", birth_year=date.today().year - 35)
    await repo.save_meal_from_digest(32, parse_digest(GOOD_DIGEST), "t:free")
    payload = await repo.advice_payload(32, "ru")
    assert payload["eaten"] > 0
    assert payload["norm"] == 1850
    assert payload["advice"]
    payload_en = await repo.advice_payload(32, "en")
    assert payload_en["advice"][0]["text"] != payload["advice"][0]["text"]
