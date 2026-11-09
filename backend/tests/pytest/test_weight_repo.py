"""Тесты записи веса и тренда через репозиторий."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.db.models import Base
from calsnap.db.repository import Repository


@pytest.fixture()
async def repo():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        yield Repository(session)
    await engine.dispose()


def clear_tables(repo):
    pass


@pytest.mark.asyncio
async def test_add_weight_updates_same_day(repo):
    await repo.add_weight(1, 80.0)
    await repo.add_weight(1, 79.5)
    points = await repo.weight_points(1)
    assert len(points) == 1                     # одна запись на день
    assert points[0].kg == 79.5
    user = await repo.get_or_create_user(1)
    assert float(user.weight_kg) == 79.5        # профиль тоже обновлён


@pytest.mark.asyncio
async def test_weight_points_window(repo):
    """Окно отсекает старые замеры и сортирует по возрастанию даты."""
    from datetime import UTC, datetime
    from decimal import Decimal

    from calsnap.db.models import Weight
    user = await repo.get_or_create_user(2)
    today = repo._today(user)
    for offset in (40, 20, 10, 0):
        repo.session.add(Weight(
            user_id=2, day=today - timedelta(days=offset),
            kg=Decimal(str(80.0 - offset * 0.01)),
            measured_at=datetime.now(UTC)))
    await repo.session.flush()
    points = await repo.weight_points(2, days=30)
    assert len(points) == 3                     # замер 40 дней назад отсечён
    assert [p.day for p in points] == sorted(p.day for p in points)


@pytest.mark.asyncio
async def test_weight_trend_flat_needs_data(repo):
    payload = await repo.weight_trend_payload(3, "ru")
    assert payload["points"] == 0
    assert payload["advice"][0]["code"] == "weight_no_data"


@pytest.mark.asyncio
async def test_weight_trend_plateau_reduces(repo):
    from datetime import UTC, datetime
    from decimal import Decimal

    from calsnap.db.models import Weight

    await repo.set_profile(4, sex="male", age=30, height_cm=180,
                           weight_kg=80, activity="sedentary",
                           goal="weight_loss")
    user = await repo.get_or_create_user(4)
    today = repo._today(user)
    for i in range(21):                          # плато 3 недели
        repo.session.add(Weight(
            user_id=4, day=today - timedelta(days=20 - i), kg=Decimal("80.0"),
            measured_at=datetime.now(UTC)))
    await repo.session.flush()
    payload = await repo.weight_trend_payload(4, "ru")
    assert payload["trend"]["weeks_off_target"] >= 2
    assert payload["adjustment"]["apply"] is True
    assert payload["adjustment"]["factor"] == 0.9
    assert "meдицинский" not in payload["disclaimer"].lower()
    assert "медицинский" in payload["disclaimer"].lower()


@pytest.mark.asyncio
async def test_weight_trend_english(repo):
    payload = await repo.weight_trend_payload(5, "en")
    assert "Weight estimate, not medical advice." in payload["disclaimer"]
    assert payload["advice"][0]["code"] == "weight_no_data"


@pytest.mark.asyncio
async def test_weekly_payload_empty(repo):
    """Пустая неделя: задача - записывать приёмы."""
    payload = await repo.weekly_payload(10, "ru")
    assert payload["days_full"] == 0
    assert payload["tasks"][0]["code"] == "task_log_more"
    assert "не медицинский" in payload["disclaimer"].lower()


@pytest.mark.asyncio
async def test_weekly_payload_with_meals(repo):
    """После приёмов недельный отчёт считает средние и белок."""
    await repo.set_profile(11, sex="male", age=30, height_cm=180,
                           weight_kg=80, activity="sedentary",
                           goal="weight_loss")
    from calsnap.core.digest import parse_digest

    digest = parse_digest({"dish": "Плов", "total_grams": 320,
                           "confidence": 0.7,
                           "items": [{"name": "рис", "grams": 200,
                                      "confidence": 0.8}],
                           "range_pct": 15})
    await repo.save_meal_from_digest(11, digest, "test:free")
    await repo.session.commit()
    payload = await repo.weekly_payload(11, "ru")
    assert payload["days_full"] == 1
    assert payload["avg_kcal"] > 0
    assert payload["protein_goal_g"] == 128      # 1.6 г на кг при 80 кг
