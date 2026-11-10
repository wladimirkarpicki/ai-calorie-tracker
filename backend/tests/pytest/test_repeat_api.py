"""Повтор приёма через BFF Mini App: список истории и запись в день.

Проверяем то, что видит пользователь Mini App: доступ только со своей
подписью initData, та же история, что у бота (единый источник
repo.recent_meals), квота и 404 на чужой приём.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.api.bff import create_app
from calsnap.bot.config import Settings
from calsnap.core.digest import parse_digest
from calsnap.db.models import Base
from calsnap.db.repository import Repository

BOT_TOKEN = "123456:AAHfakeTokenForTests"
USER_ID = 77


def signed_init_data(user_id: int = USER_ID) -> str:
    """Подписанный initData пользовательского бота (как в Mini App)."""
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


async def _seed(engine, user_id: int = USER_ID) -> int:
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        repo = Repository(session)
        digest = parse_digest({
            "dish": "Плов", "total_grams": 320, "confidence": 0.85,
            "items": [{"name": "рис", "grams": 180, "confidence": 0.9}],
            "range_pct": 15,
        })
        meal_id = await repo.save_meal_from_digest(
            user_id, digest, "test:repeat", photo_file_id=None,
            photo_ttl_hours=24)
        await session.commit()
        return meal_id


def test_recent_requires_auth(client):
    assert client.get("/api/meals/recent").status_code == 401


async def test_recent_lists_history(client):
    meal_id = await _seed(client.engine)
    response = client.get("/api/meals/recent", headers={
        "X-Telegram-Init-Data": signed_init_data()})
    assert response.status_code == 200
    meals = response.json()["meals"]
    assert len(meals) == 1
    assert meals[0]["meal_id"] == meal_id
    assert meals[0]["kcal_mid"] > 0
    assert meals[0]["day"]
    assert meals[0]["items_count"] == 1


async def test_recent_limit_validated(client):
    await _seed(client.engine)
    bad = client.get("/api/meals/recent?limit=0", headers={
        "X-Telegram-Init-Data": signed_init_data()})
    assert bad.status_code == 400


async def test_repeat_writes_today_meal(client):
    meal_id = await _seed(client.engine)
    response = client.post("/api/meals/repeat",
                           json={"meal_id": meal_id},
                           headers={"X-Telegram-Init-Data":
                                    signed_init_data()})
    assert response.status_code == 200
    body = response.json()
    assert body["meal_id"] != meal_id
    # источник тот же, что у бота: дневной итог из today_payload
    assert body["today"]["quota"]["used"] == 2
    assert len(body["today"]["meals"]) == 2


async def test_repeat_foreign_meal_404(client):
    await _seed(client.engine, user_id=999)
    response = client.post("/api/meals/repeat",
                           json={"meal_id": 1},
                           headers={"X-Telegram-Init-Data":
                                    signed_init_data()})
    assert response.status_code == 404


async def test_repeat_quota_exhausted_429(client):
    """Лимит - это число приёмов за день: на пятом повтор уже 429."""
    meal_id = await _seed(client.engine)
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    for _ in range(4):
        assert client.post("/api/meals/repeat", json={"meal_id": meal_id},
                           headers=headers).status_code == 200
    exhausted = client.post("/api/meals/repeat", json={"meal_id": meal_id},
                            headers=headers)
    assert exhausted.status_code == 429
