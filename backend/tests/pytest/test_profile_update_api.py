"""BFF-тест обновления профиля из Mini App (docs/19, B.8).

Раньше POST /api/profile сохранял поля профиля, но не пересчитывал
норму: Mini App показывал старые калории после смены веса или цели.
Тест ходит через настоящий BFF (create_app + TestClient) и проверяет
и ответ, и то, что норма лежит в БД после завершения запроса
(сессия закоммичена, а не откачена).
"""

from __future__ import annotations

import asyncio
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.api.bff import create_app
from calsnap.bot.config import Settings
from calsnap.core.norm import Profile, daily_norm_kcal
from calsnap.db.models import Base, User

BOT_TOKEN = "123456:AAHfakeTokenForTests"
USER_ID = 77
AGE = 30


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


def _profile(**overrides) -> dict:
    """Профиль с фиксированным возрастом (год рождения от текущего)."""
    payload = {
        "sex": "male",
        "height_cm": 180,
        "weight_kg": 80,
        "activity": "sedentary",
        "goal": "weight_loss",
        "birth_year": date.today().year - AGE,
    }
    payload.update(overrides)
    return payload


def _expected_norm(**fields) -> int:
    """Та же норма, что считает бот в онбординге (core.norm)."""
    defaults = {"sex": "male", "age": AGE, "height_cm": 180, "weight_kg": 80,
                "activity": "sedentary", "goal": "weight_loss"}
    defaults.update(fields)
    return daily_norm_kcal(Profile(**defaults))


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


async def _stored_norm(engine, user_id: int = USER_ID):
    """Норма из отдельной сессии: доказательство, что данные закоммичены."""
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        user = await session.get(User, user_id)
        return user.norm_kcal


def test_profile_post_recalculates_and_persists_norm(client):
    response = client.post("/api/profile", json=_profile(),
                           headers={"X-Telegram-Init-Data": signed_init_data()})
    assert response.status_code == 200
    body = response.json()
    # 80 кг, 180 см, 30 лет, sedentary, weight_loss -> 1816 (как в unit-тесте)
    assert body["norm_kcal"] == 1816
    assert asyncio.run(_stored_norm(client.engine)) == 1816


def test_profile_post_recalculates_on_weight_change(client):
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    assert client.post("/api/profile", json=_profile(),
                       headers=headers).json()["norm_kcal"] == 1816

    after = client.post("/api/profile", json=_profile(weight_kg=90),
                        headers=headers).json()["norm_kcal"]
    assert after == _expected_norm(weight_kg=90)
    assert after > 1816, "норма не выросла при наборе веса"
    assert asyncio.run(_stored_norm(client.engine)) == after


def test_profile_post_recalculates_on_goal_change(client):
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    client.post("/api/profile", json=_profile(), headers=headers)

    after = client.post("/api/profile", json={"goal": "mass"},
                        headers=headers).json()["norm_kcal"]
    assert after == _expected_norm(goal="mass")
    assert after > 1816, "норма не выросла при цели набора массы"


def test_profile_get_reflects_updated_norm(client):
    headers = {"X-Telegram-Init-Data": signed_init_data()}
    client.post("/api/profile", json=_profile(goal="mass"), headers=headers)

    profile = client.get("/api/profile", headers=headers).json()
    assert profile["norm_kcal"] == _expected_norm(goal="mass")
    assert profile["goal"] == "mass"
    assert profile["weight_kg"] == 80.0
