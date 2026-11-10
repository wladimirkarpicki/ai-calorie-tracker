"""Экспорт данных через BFF (152-ФЗ, ст. 20): JSON-архив и CSV-дневник.

Проверяем то, что видит пользователь Mini App: доступ только со своей
подписью initData, форматы, имя файла и локальные даты приёмов.
"""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC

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

    async def _init():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    import asyncio

    asyncio.run(_init())
    app = create_app(settings, async_sessionmaker(engine, expire_on_commit=False))
    with TestClient(app) as test_client:
        test_client.engine = engine
        yield test_client


async def _seed(engine, tz: str | None = None) -> None:
    """Приём пищи и взвешивание: то, что должно попасть в выгрузку."""
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async with factory() as session:
        repo = Repository(session)
        if tz:
            await repo.get_or_create_user(USER_ID, tz=tz)
        digest = parse_digest({
            "dish": "Плов", "total_grams": 320, "confidence": 0.85,
            "items": [{"name": "рис", "grams": 180, "confidence": 0.9}],
            "range_pct": 15,
        })
        meal_id = await repo.save_meal_from_digest(
            USER_ID, digest, "test:export",
            photo_file_id=None, photo_ttl_hours=0)
        # время приёма фиксируем: локальная дата зависит от тайзоны
        from datetime import datetime

        from calsnap.db.models import Meal

        meal = await session.get(Meal, meal_id)
        meal.eaten_at = datetime(2026, 11, 5, 22, 30,
                                 tzinfo=UTC)
        await repo.add_weight(USER_ID, 82.4)
        await session.commit()


def test_export_requires_auth(client):
    assert client.get("/api/export").status_code == 401


async def test_export_json_is_user_data(client):
    await _seed(client.engine)
    response = client.get("/api/export", headers={
        "X-Telegram-Init-Data": signed_init_data()})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    data = response.json()
    assert data["profile"]["user_id"] == USER_ID
    assert len(data["meals"]) == 1
    assert data["meals"][0]["items"][0]["dish"] == "рис"
    assert len(data["weights"]) == 1
    assert "attachment" in response.headers["content-disposition"]
    assert response.headers["content-disposition"].endswith('.json"')


async def test_export_csv_flattens_items_and_local_day(client):
    await _seed(client.engine, tz="Europe/Moscow")
    response = client.get("/api/export?fmt=csv", headers={
        "X-Telegram-Init-Data": signed_init_data()})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "calsnap-export-" in response.headers["content-disposition"]
    body = response.content.decode("utf-8")
    assert body.startswith("\ufeff")            # BOM для Excel
    rows = list(csv.reader(io.StringIO(body.lstrip("\ufeff"))))
    header, row = rows[0], rows[1]
    values = dict(zip(header, row, strict=True))
    assert values["dish"] == "рис"
    assert values["day"] == "2026-11-06"        # 22:30 UTC = 01:30 MSK
    assert values["time"] == "01:30"
    assert values["photo_retained"] == "no"


def test_export_ignores_unknown_params(client):
    response = client.get("/api/export?fmt=csv&weights=1", headers={
        "X-Telegram-Init-Data": signed_init_data()})
    # weights=1 не ломает выгрузку: параметр просто игнорируется схемой
    assert response.status_code == 200


def test_export_bad_format(client):
    response = client.get("/api/export?fmt=xlsx", headers={
        "X-Telegram-Init-Data": signed_init_data()})
    assert response.status_code == 400


async def test_export_does_not_leak_other_users(client):
    await _seed(client.engine)
    other = signed_init_data(user_id=999)
    response = client.get("/api/export", headers={
        "X-Telegram-Init-Data": other})
    assert response.status_code == 200
    assert response.json()["meals"] == []
    assert response.json()["weights"] == []
