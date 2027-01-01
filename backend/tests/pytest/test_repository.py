"""Тесты репозитория на SQLite (aiosqlite).

Запуск: pytest (CI), где стоят sqlalchemy[asyncio] и aiosqlite.
Локальный unittest их не пикает: отдельная папка вне discovery.
"""

from __future__ import annotations

from datetime import date

import pytest

from calsnap.core.digest import parse_digest
from calsnap.db.models import Base
from calsnap.db.repository import Repository

SQLITE_URL = "sqlite+aiosqlite:///:memory:"

GOOD_DIGEST = {
    "dish": "Плов с курицей",
    "total_grams": 320,
    "confidence": 0.72,
    "items": [
        {"name": "рис отварной", "grams": 180, "confidence": 0.8},
        {"name": "курица", "grams": 90, "confidence": 0.7},
    ],
    "alcohol_grams": 0,
    "range_pct": 15,
}


@pytest.fixture()
async def repo():
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    engine = create_async_engine(SQLITE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield Repository(session)
    await engine.dispose()


@pytest.mark.asyncio
async def test_profile_and_norm(repo):
    user = await repo.set_profile(
        1, sex="male", age=30, height_cm=180, weight_kg=80,
        activity="sedentary", goal="weight_loss", birth_year=date.today().year - 30,
    )
    assert user.norm_kcal == 1816
    payload = await repo.profile_payload(1, "ru")
    assert payload["norm_kcal"] == 1816
    assert payload["tariff"] == "free"


@pytest.mark.asyncio
async def test_meal_from_digest_and_today(repo):
    await repo.set_profile(1, sex="female", age=35, height_cm=165,
                           weight_kg=65, activity="light",
                           goal="maintain")
    digest = parse_digest(GOOD_DIGEST)
    meal_id = await repo.save_meal_from_digest(1, digest, "test-model:free")
    assert meal_id > 0
    macros = await repo.digest_macros(meal_id)
    assert macros["protein_g"] > 0

    today = await repo.today_payload(1, "ru")
    assert today["eaten"] > 0
    assert today["quota"]["used"] == 1
    assert today["quota"]["limit"] == 5
    assert len(today["meals"]) == 1
    assert today["meals"][0]["kcal_min"] <= today["meals"][0]["kcal_max"]

    quota = await repo.quota_payload(1)
    assert quota["left"] == 4


@pytest.mark.asyncio
async def test_scale_last_meal(repo):
    digest = parse_digest(GOOD_DIGEST)
    await repo.save_meal_from_digest(2, digest, "test-model:free")
    before = await repo.today_payload(2, "ru")
    await repo.scale_last_meal(2, 0.5)
    after = await repo.today_payload(2, "ru")
    assert after["eaten"] < before["eaten"]


@pytest.mark.asyncio
async def test_delete_meal(repo):
    digest = parse_digest(GOOD_DIGEST)
    meal_id = await repo.save_meal_from_digest(3, digest, "test-model:free")
    await repo.delete_meal(3, meal_id)
    today = await repo.today_payload(3, "ru")
    assert today["meals"] == []
    assert today["quota"]["used"] == 0


@pytest.mark.asyncio
async def test_stats_week(repo):
    await repo.set_profile(4, sex="male", age=30, height_cm=180,
                           weight_kg=80, activity="sedentary",
                           goal="weight_loss")
    digest = parse_digest(GOOD_DIGEST)
    await repo.save_meal_from_digest(4, digest, "test-model:free")
    stats = await repo.stats_payload(4, "week", "ru")
    assert len(stats["bars"]) == 7
    assert stats["avg_kcal"] > 0


@pytest.mark.asyncio
async def test_render_today(repo):
    digest = parse_digest(GOOD_DIGEST)
    await repo.save_meal_from_digest(5, digest, "test-model:free")
    text = await repo.render_today(5, "ru")
    assert "Съедено" in text


@pytest.mark.asyncio
async def test_export_data_is_scoped_to_user(repo):
    """152-ФЗ ст. 20: выгрузка отдаёт только данные своего субъекта."""
    digest = parse_digest(GOOD_DIGEST)
    await repo.save_meal_from_digest(6, digest, "test-model:free")
    await repo.save_meal_from_digest(7, digest, "test-model:free")
    await repo.add_weight(6, 80.0)

    mine = await repo.export_data(6, "ru")
    assert len(mine["meals"]) == 1
    assert len(mine["weights"]) == 1
    assert [i["dish"] for i in mine["meals"][0]["items"]] == [
        "рис отварной", "курица"]
    assert mine["profile"]["user_id"] == 6
    assert mine["note"]

    other = await repo.export_data(7, "en")
    assert len(other["meals"]) == 1
    assert other["weights"] == []


@pytest.mark.asyncio
async def test_export_skips_deleted_meals(repo):
    """Удалённый приём не возвращается ни в дневник, ни в выгрузку."""
    digest = parse_digest(GOOD_DIGEST)
    meal_id = await repo.save_meal_from_digest(8, digest, "test-model:free")
    await repo.delete_meal(8, meal_id)
    data = await repo.export_data(8, "ru")
    assert data["meals"] == []
    assert await repo.export_items(8) == []


@pytest.mark.asyncio
async def test_export_items_skips_hidden_and_falls_back(repo):
    """Скрытый ингредиент не выгружается; приём без состава даёт строку."""
    digest = parse_digest({
        "dish": "Салат",
        "total_grams": 200,
        "confidence": 0.7,
        "items": [
            {"name": "огурец", "grams": 100, "confidence": 0.8},
            {"name": "скрыто", "grams": 50, "confidence": 0.8,
             "hidden": True},
        ],
        "range_pct": 10,
    })
    await repo.save_meal_from_digest(9, digest, "test-model:free")
    rows = await repo.export_items(9)
    assert [r.dish for r in rows] == ["огурец"]
    assert rows[0].grams == 100.0

    # приём без состава: одна строка с агрегатами приёма
    repo.session.add(_meal_without_items(9))
    await repo.session.commit()
    rows = await repo.export_items(9)
    assert len(rows) == 2
    assert rows[1].dish == "блюдо"
    assert rows[1].kcal_min == 300


def _meal_without_items(user_id: int):
    from datetime import UTC, datetime

    from calsnap.db.models import Meal

    return Meal(user_id=user_id, eaten_at=datetime.now(UTC),
                meal_type="dinner", source="manual", status="manual",
                kcal_min=300, kcal_max=400, protein_g=20, fat_g=10,
                carbs_g=30, confidence=0.6, model="manual",
                created_at=datetime.now(UTC))
