"""Топ-блюд периода через BFF: данные Mini App для диетолога.

Проверяем ровно то, что увидят экраны: поле top в /api/stats —
блюдо, число приёмов, граммы, ккал и доля калоража периода.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.api.bff import create_app
from calsnap.bot.config import Settings
from calsnap.core.digest import parse_digest
from calsnap.db.models import Base, Meal
from calsnap.db.repository import Repository

BOT_TOKEN = "123456:AAHfakeTokenForTests"
USER_ID = 78


def signed_init_data(user_id: int = USER_ID) -> str:
    import hashlib
    import hmac
    from urllib.parse import urlencode

    fields = {
        "auth_date": "9999999999",
        "user": json.dumps({"id": user_id, "first_name": "Test"}),
    }
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, data_check_string.encode(),
                              hashlib.sha256).hexdigest()
    return urlencode(fields)


@pytest.fixture()
def client():
    settings = Settings(bot_token=BOT_TOKEN, openrouter_api_key="k",
                        database_url="sqlite+aiosqlite:///:memory:",
                        redis_url="redis://localhost:6379/0")
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    import asyncio

    async def _init():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_init())
    app = create_app(settings, async_sessionmaker(engine, expire_on_commit=False))
    with TestClient(app) as test_client:
        test_client.engine = engine
        yield test_client


async def _seed(engine, dishes: list[tuple[str, int]]) -> None:
    """Приёмы за сегодня: dish -> total_grams (один приём на блюдо)."""
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async with factory() as session:
        repo = Repository(session)
        await repo.get_or_create_user(USER_ID)
        for dish, grams in dishes:
            digest = parse_digest({
                "dish": dish, "total_grams": grams, "confidence": 0.9,
                "items": [{"name": dish, "grams": grams, "confidence": 0.9}],
                "range_pct": 10,
            })
            meal_id = await repo.save_meal_from_digest(
                USER_ID, digest, "test:top",
                photo_file_id=None, photo_ttl_hours=0)
            meal = await session.get(Meal, meal_id)
            meal.eaten_at = datetime.now(UTC)
        await session.commit()


def _top(client, period: str = "day"):
    response = client.get(f"/api/stats?period={period}", headers={
        "X-Telegram-Init-Data": signed_init_data()})
    assert response.status_code == 200
    return response.json()["top"]


async def test_top_ranks_by_times_then_kcal(client):
    await _seed(client.engine,
                [("Плов", 300), ("Плов", 200), ("Салат", 200)])
    rows = _top(client, "day")
    assert rows[0]["dish"] == "Плов"
    assert rows[0]["times"] == 2
    assert [r["dish"] for r in rows] == ["Плов", "Салат"]
    assert all("share_pct" in r and "kcal" in r for r in rows)


async def test_top_empty_when_no_meals(client):
    assert _top(client) == []


async def test_top_respects_limit(client):
    await _seed(client.engine,
                [(f"Блюдо {i}", 100) for i in range(7)])
    assert len(_top(client)) == 5


async def test_top_does_not_leak_other_users(client):
    await _seed(client.engine, [("Плов", 300)])
    response = client.get("/api/stats?period=week", headers={
        "X-Telegram-Init-Data": signed_init_data(user_id=999)})
    assert response.status_code == 200
    assert response.json()["top"] == []
