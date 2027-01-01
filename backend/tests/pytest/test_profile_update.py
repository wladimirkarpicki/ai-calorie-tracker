"""Тест пересчёта нормы при обновлении профиля (Mini App)."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.db.models import Base
from calsnap.db.repository import Repository

PROFILE = {
    "sex": "male", "age": 30, "height_cm": 180, "weight_kg": 80,
    "activity": "sedentary", "goal": "weight_loss",
    # Возраст в коде считается от текущего года: фиксированный год
    # рождения ломал ожидаемую норму каждое 1 января.
    "birth_year": date.today().year - 30,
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
async def test_norm_recalculated_on_weight_change(repo):
    await repo.set_profile(1, **PROFILE)
    assert (await repo.profile_payload(1, "ru"))["norm_kcal"] == 1816

    await repo.update_profile_and_norm(1, {"weight_kg": 90})
    after = (await repo.profile_payload(1, "ru"))["norm_kcal"]
    assert after > 1816, "норма не выросла прибавом веса"


@pytest.mark.asyncio
async def test_norm_recalculated_on_goal_change(repo):
    await repo.set_profile(1, **PROFILE)
    await repo.update_profile_and_norm(1, {"goal": "mass"})
    after = (await repo.profile_payload(1, "ru"))["norm_kcal"]
    assert after > 1816, "норма не выросла при цели набора массы"


@pytest.mark.asyncio
async def test_norm_not_recalculated_when_data_missing(repo):
    await repo.set_profile(1, sex="male", activity="sedentary")
    await repo.update_profile_and_norm(1, {"goal": "mass"})
    profile = await repo.profile_payload(1, "ru")
    assert profile["norm_kcal"] == 2000, "норма не должна считаться без данных"
