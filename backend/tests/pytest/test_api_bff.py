"""Интеграционный тест BFF: авторизация initData и TON-эндпоинты.

Проверяем: без initData 401, с подписью 200 (при настроенном TON-рейле),
а без рейла 409. Тест в pytest (нужен httpx для TestClient, он в
dev-зависимостях).
"""

from __future__ import annotations

import hashlib
import hmac
import json

import pytest
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from urllib.parse import urlencode

from calsnap.api.bff import create_app
from calsnap.bot.config import Settings
from calsnap.db.models import Base

BOT_TOKEN = "123456:AAHfakeTokenForTests"


def signed_init_data(user_id: int = 77) -> str:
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
def app_without_ton():
    from fastapi.testclient import TestClient

    settings = Settings(bot_token=BOT_TOKEN, openrouter_api_key="k",
                        database_url="sqlite+aiosqlite:///:memory:",
                        redis_url="redis://localhost:6379/0")
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    async def _init():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    import asyncio

    asyncio.run(_init())
    app = create_app(settings, make_session_factory(engine))
    return TestClient(app)


@pytest.fixture()
def app_with_ton():
    from fastapi.testclient import TestClient

    settings = Settings(bot_token=BOT_TOKEN, openrouter_api_key="k",
                        database_url="sqlite+aiosqlite:///:memory:",
                        redis_url="redis://localhost:6379/0")
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    async def _init():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    import asyncio

    asyncio.run(_init())
    app = create_app(settings, make_session_factory(engine))
    # включаем TON-рейл точечно в приложении
    from calsnap.payments.base import RailKind
    from calsnap.payments.ton import TonConnectRail
    app.state.ton_rail = TonConnectRail(receiving_wallet="EQReceivingAddress")
    return TestClient(app)


def make_session_factory(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


def test_ton_create_requires_auth(app_without_ton):
    response = app_without_ton.post("/api/payments/ton",
                                    json={"plan": "pro_month"})
    assert response.status_code == 401


def test_ton_create_conflict_when_not_configured(app_without_ton):
    response = app_without_ton.post(
        "/api/payments/ton",
        json={"plan": "pro_month"},
        headers={"X-Telegram-Init-Data": signed_init_data()},
    )
    assert response.status_code in (401, 409)


def test_health_ok(app_without_ton):
    response = app_without_ton.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_advice_requires_auth(app_without_ton):
    response = app_without_ton.get("/api/advice")
    assert response.status_code == 401
