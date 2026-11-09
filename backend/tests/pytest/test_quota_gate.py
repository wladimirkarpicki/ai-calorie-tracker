"""Гейт дневной квоты в BFF Mini App (аудит H-1, docs/23).

Эндпоинты /api/meals/* тратят внешние контуры (vision-цепочка,
barcode-лукапы). Раньше лимит не проверялся и free-тариф обходился.
Тест не ходит в сеть: vision-модель и barcode подменяются, а на
исчерпанной квоте эндпоинт обязан ответить 429 ДО любого вызова.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime
from urllib.parse import urlencode

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.api.bff import create_app
from calsnap.bot.config import Settings
from calsnap.core.digest import Digest, DigestItem
from calsnap.db.models import Base, Meal

BOT_TOKEN = "123456:AAHfakeTokenForTests"


def signed_init_data(user_id: int = 4242) -> str:
    fields = {
        "auth_date": "9999999999",
        "user": json.dumps({"id": user_id, "first_name": "Quota"}),
    }
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, data_check_string.encode(),
                              hashlib.sha256).hexdigest()
    return urlencode(fields)


USER = {"X-Telegram-Init-Data": signed_init_data()}


def _fake_digest() -> Digest:
    return Digest(
        dish="плов", total_grams=300.0, confidence=0.8,
        items=(DigestItem(name="плов", grams=300.0, confidence=0.8),))


async def _async_digest(**_kwargs) -> Digest:
    return _fake_digest()


@pytest.fixture()
def client(tmp_path):
    from fastapi.testclient import TestClient

    db = tmp_path / "quota.sqlite3"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db}")

    async def _init():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    import asyncio

    asyncio.run(_init())
    settings = Settings(bot_token=BOT_TOKEN, openrouter_api_key="k",
                        database_url=f"sqlite+aiosqlite:///{db}",
                        redis_url="redis://localhost:6379/0")
    factory = async_sessionmaker(engine, expire_on_commit=False)
    app = create_app(settings, factory)

    def burn_meals(count: int) -> None:
        async def _burn():
            async with factory() as session:
                for _ in range(count):
                    session.add(Meal(
                        user_id=4242, eaten_at=datetime.now(UTC),
                        meal_type="snack", source="photo", status="recognized",
                        kcal_min=100, kcal_max=200, created_at=datetime.now(UTC)))
                await session.commit()

        asyncio.run(_burn())

    tc = TestClient(app)
    tc.burn_meals = burn_meals
    return tc


def test_text_endpoint_429_when_quota_exhausted(client, monkeypatch):
    # сеть не нужна: гейт обязан сработать до вызова цепочки
    def _boom(*args, **kwargs):
        raise AssertionError("vision chain must not be called")

    monkeypatch.setattr("calsnap.vision.text.parse_text_meal", _boom)
    client.burn_meals(5)   # FREE_DAILY_LIMIT
    r = client.post("/api/meals/text", json={"text": "плов 300 г"},
                    headers=USER)
    assert r.status_code == 429
    assert "quota" in r.json()["detail"]
    # и на save-эндпоинте то же самое
    r = client.post("/api/meals/text/save", json={"text": "плов 300 г"},
                    headers=USER)
    assert r.status_code == 429


def test_barcode_endpoint_429_when_quota_exhausted(client, monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("barcode lookup must not be called")

    monkeypatch.setattr("calsnap.core.barcode.BarcodeLookup.lookup", _boom)
    client.burn_meals(5)
    r = client.post("/api/meals/barcode", json={"barcode": "4600702000000"},
                    headers=USER)
    assert r.status_code == 429
    r = client.post("/api/meals/barcode/save", json={"barcode": "4600702000000"},
                    headers=USER)
    assert r.status_code == 429


def test_text_endpoint_passes_with_quota_left(client, monkeypatch):
    monkeypatch.setattr("calsnap.vision.text.parse_text_meal", _async_digest)
    client.burn_meals(3)   # осталось 2 из 5
    r = client.post("/api/meals/text", json={"text": "плов 300 г"},
                    headers=USER)
    assert r.status_code == 200
    assert r.json()["digest"]["dish"] == "плов"


def test_meals_endpoints_require_init_data(client):
    r = client.post("/api/meals/text", json={"text": "плов 300 г"})
    assert r.status_code == 401


def test_init_data_header_name_is_exact(client):
    """Регрессия: Header(default='') без alias искал заголовок 'user',
    из-за чего ВЕСЬ авторизованный контур Mini App отвечал 401.
    Старые тесты проверяли только 401, поэтому баг не ловился."""
    r = client.get("/api/quota", headers=USER)
    assert r.status_code == 200
    assert r.json() == {"used": 0, "limit": 5, "left": 5, "tariff": "free"}
