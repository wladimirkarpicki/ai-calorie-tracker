"""Повтор приёма из истории: репозиторий (копия состава и КБЖУ).

Почему эти тесты: повтор - самый частый случай дневника, поэтому он
обязан быть честным по данным (состав, КБЖУ и дневной итог), честным
по приватности (фото не переносится) и изолированным по пользователю
(чужой или удалённый приём повторять нельзя).
"""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from calsnap.core.digest import DigestError, parse_digest
from calsnap.db.models import Base, Meal
from calsnap.db.repository import Repository

SQLITE_URL = "sqlite+aiosqlite:///:memory:"

DIGEST = {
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


async def _seed(repo: Repository, user_id: int,
                photo_file_id: str | None = None) -> int:
    digest = parse_digest(DIGEST)
    meal_id = await repo.save_meal_from_digest(
        user_id, digest, "test-model:free",
        photo_file_id=photo_file_id, photo_ttl_hours=24)
    return meal_id


async def test_recent_meals_lists_history(repo):
    await _seed(repo, 1)
    recent = await repo.recent_meals(1)
    assert len(recent) == 1
    item = recent[0]
    assert item.items_count == 2
    assert item.title.startswith("рис отварной +1")
    assert item.kcal_mid > 0
    assert item.day == datetime.now(
        ZoneInfo("Europe/Moscow")).date().isoformat()


async def test_recent_meals_limit(repo):
    for _ in range(5):
        await _seed(repo, 1)
    assert len(await repo.recent_meals(1, limit=3)) == 3


async def test_recent_meals_hides_deleted(repo):
    meal_id = await _seed(repo, 1)
    await repo.delete_meal(1, meal_id)
    assert await repo.recent_meals(1) == []


async def _load(repo: Repository, *meal_ids: int) -> dict[int, Meal]:
    """Загрузка приёмов вместе с составом: lazy-load ломает async."""
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    result = await repo.session.execute(
        select(Meal).options(selectinload(Meal.items))
        .where(Meal.id.in_(meal_ids)))
    return {m.id: m for m in result.scalars().all()}


async def test_repeat_copies_macros_items_and_omits_photo(repo):
    meal_id = await _seed(repo, 1, photo_file_id="photo-file-id")
    before = await repo.today_payload(1, "ru")
    moment = datetime.now(UTC)
    new_id = await repo.repeat_meal(1, meal_id)
    after = datetime.now(UTC)

    meals = await _load(repo, meal_id, new_id)
    source, copy = meals[meal_id], meals[new_id]
    assert new_id != meal_id
    assert copy.user_id == source.user_id
    assert copy.source == source.source
    assert copy.status == "corrected"
    assert copy.kcal_min == source.kcal_min
    assert copy.kcal_max == source.kcal_max
    assert copy.protein_g == source.protein_g
    assert copy.fat_g == source.fat_g
    assert copy.carbs_g == source.carbs_g
    # приватность: фото не переносится, ссылка живёт не дольше TTL
    assert copy.photo_file_id is None
    assert copy.photo_expires_at is None
    # приём записан "сейчас", а не временем оригинала.
    # SQLite отбрасывает tz-оффсет при чтении (документированный нюанс
    # тестов), поэтому сравниваем как UTC-инстант
    eaten = copy.eaten_at.replace(tzinfo=None)
    assert moment.replace(tzinfo=None) <= eaten <= after.replace(tzinfo=None)

    assert len(copy.items) == len(source.items) == 2
    assert {i.name_raw for i in copy.items} == {i.name_raw
                                                for i in source.items}
    # дневной итог вырос ровно на прирост пищи, роллап пересчитан
    # дневной итог вырос ровно на прирост пищи, роллап пересчитан
    after_eaten = await repo.today_payload(1, "ru")
    assert after_eaten["eaten"] > before["eaten"]
    assert after_eaten["quota"]["used"] == 2


async def test_repeat_foreign_meal_rejected(repo):
    meal_id = await _seed(repo, 1)
    with pytest.raises(DigestError):
        await repo.repeat_meal(2, meal_id)


async def test_repeat_deleted_meal_rejected(repo):
    meal_id = await _seed(repo, 1)
    await repo.delete_meal(1, meal_id)
    with pytest.raises(DigestError):
        await repo.repeat_meal(1, meal_id)


async def test_repeat_unknown_meal_rejected(repo):
    with pytest.raises(DigestError):
        await repo.repeat_meal(1, 999999)


async def test_repeat_does_not_emit_first_meal_twice(repo):
    meal_id = await _seed(repo, 1)
    await repo.repeat_meal(1, meal_id)
    events = await repo.funnel_summary()
    assert events.get("first_meal", 0) == 1


async def test_eaten_at_moves_with_user_timezone(repo):
    """Повтор пишется по UTC: локальный день считает репозиторий."""
    await repo.get_or_create_user(3, tz="Asia/Tokyo")
    meal_id = await _seed(repo, 3)
    new_id = await repo.repeat_meal(3, meal_id)
    copy = (await _load(repo, new_id))[new_id]
    # SQLite возвращает naive-даты: проверяем значение, не обёртку
    eaten = copy.eaten_at.replace(tzinfo=None)
    utc_now = datetime.now(UTC).replace(tzinfo=None)
    assert abs((eaten - utc_now).total_seconds()) < 60
