"""Интеграционный тест BFF: авторизация initData, TON-эндпоинты и
Cryptomus-вебхук под флагами рейлов.

Решение 2026-11-12 (карточка t_83271a77, Q5(a)): без TON_ENABLE=1 и
CRYPTOMUS_ENABLE=1 эндпоинты этих рейлов отвечают 409 и не выполняют
действий; с флагом работают как раньше.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.api.bff import create_app
from calsnap.bot.config import Settings
from calsnap.db.models import Base, Payment
from calsnap.payments.base import PlanKind

BOT_TOKEN = "123456:AAHfakeTokenForTests"
WEBHOOK_KEY = "test-webhook-key"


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


def signed_cryptomus_webhook(reference: str) -> tuple[dict, dict]:
    """Тело вебхука и заголовок sign: BFF читает подпись из headers."""
    data = {"order_id": reference, "status": "paid", "is_final": True,
            "txid": "tx_bff_1", "payment_amount_usd": "2.99"}
    normalized = json.dumps(data, separators=(",", ":"))
    sign = hashlib.md5(base64.b64encode(normalized.encode()) +
                       WEBHOOK_KEY.encode()).hexdigest()
    return data, {"sign": sign}


def make_session_factory(engine):
    return async_sessionmaker(engine, expire_on_commit=False)


def _make_app(monkeypatch):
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
    return TestClient(app), engine


@pytest.fixture()
def app_without_ton(monkeypatch):
    monkeypatch.delenv("TON_ENABLE", raising=False)
    monkeypatch.delenv("CRYPTOMUS_ENABLE", raising=False)
    client, _ = _make_app(monkeypatch)
    return client


@pytest.fixture()
def app_with_ton(monkeypatch):
    monkeypatch.setenv("TON_ENABLE", "1")
    monkeypatch.setenv("TON_RECEIVING_WALLET", "EQReceivingAddress")
    client, _ = _make_app(monkeypatch)
    return client


@pytest.fixture()
def app_with_cryptomus(monkeypatch):
    monkeypatch.setenv("CRYPTOMUS_ENABLE", "1")
    monkeypatch.setenv("CRYPTOMUS_WEBHOOK_KEY", WEBHOOK_KEY)
    client, engine = _make_app(monkeypatch)
    return client, engine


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
    assert response.status_code == 409


def test_ton_verify_conflict_when_not_configured(app_without_ton):
    response = app_without_ton.post(
        "/api/payments/ton/verify",
        json={"reference": "p77-1"},
        headers={"X-Telegram-Init-Data": signed_init_data()},
    )
    assert response.status_code == 409


def test_ton_create_ok_when_flag_on(app_with_ton):
    response = app_with_ton.post(
        "/api/payments/ton",
        json={"plan": "pro_month"},
        headers={"X-Telegram-Init-Data": signed_init_data()},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["reference"].startswith("p77-")
    assert data["memo"]
    assert data["amount_usd"] == "2.99"


def test_ton_verify_unknown_reference_when_flag_on(app_with_ton):
    response = app_with_ton.post(
        "/api/payments/ton/verify",
        json={"reference": "p77-missing"},
        headers={"X-Telegram-Init-Data": signed_init_data()},
    )
    assert response.status_code == 200
    assert response.json()["outcome"] == "ignored"


def test_cryptomus_webhook_conflict_when_flag_off(app_without_ton):
    body, headers = signed_cryptomus_webhook("p77-1")
    response = app_without_ton.post("/webhook/cryptomus", json=body,
                                    headers=headers)
    assert response.status_code == 409
    assert response.json()["detail"] == "cryptomus rail is not configured"


def test_cryptomus_webhook_grants_pro_when_flag_on(app_with_cryptomus):
    client, engine = app_with_cryptomus
    reference = "p77-crypto-1"
    body, headers = signed_cryptomus_webhook(reference)

    async def _add_payment():
        factory = make_session_factory(engine)
        async with factory() as session:
            session.add(Payment(id=reference, user_id=77,
                                provider="crypto",
                                sku=PlanKind.PRO_MONTH.value,
                                status="pending",
                                created_at=datetime.now(UTC)))
            await session.commit()

    import asyncio

    asyncio.run(_add_payment())

    response = client.post("/webhook/cryptomus", json=body, headers=headers)
    assert response.status_code == 200
    assert response.json()["result"] == "paid"

    async def _tariff():
        from calsnap.db.repository import Repository

        factory = make_session_factory(engine)
        async with factory() as session:
            repo = Repository(session)
            user = await repo.get_or_create_user(77)
            return user.tariff

    assert asyncio.run(_tariff()) == "pro_month"


def test_health_ok(app_without_ton):
    response = app_without_ton.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_advice_requires_auth(app_without_ton):
    response = app_without_ton.get("/api/advice")
    assert response.status_code == 401
