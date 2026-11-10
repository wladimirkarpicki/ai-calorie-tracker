"""Регистрация роутеров и разделение ролей токенов (BLK-7, docs/21).

Два бага-класса "определено, но не смонтировано":
1. админ-роутер (/health, /stats) был мёртвым кодом;
2. initData верифицировался по BOT_TOKEN, хотя подписывает его
   пользовательский бот.

Фикс: build_dispatcher монтирует админ-роутер (в роль admin - только
его, в user - ко всем, если ADMIN_BOT_TOKEN не задан), BFF верифицирует
по user_bot_token.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from urllib.parse import urlencode

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.api.bff import create_app
from calsnap.bot.config import Settings
from calsnap.bot_main import build_dispatcher
from calsnap.db.models import Base

ADMIN_TOKEN = "111:admin-bot-token"
USER_TOKEN = "222:user-bot-token"


def _settings(role: str = "user", admin_token: str = "") -> Settings:
    return Settings(bot_token=ADMIN_TOKEN, openrouter_api_key="k",
                    database_url="sqlite+aiosqlite:///:memory:",
                    redis_url="redis://localhost:6379/0",
                    user_bot_token=USER_TOKEN, admin_bot_token=admin_token,
                    bot_role=role)


def _dispatcher_router_names(settings) -> list[str]:
    dp = build_dispatcher(settings, repo_factory=lambda: None, queue=None)
    return [r.name for r in dp.sub_routers]


def test_admin_router_is_mounted_in_admin_role():
    names = _dispatcher_router_names(_settings(role="admin"))
    assert "admin" in names, "админ-роутер должен быть смонтирован"


def test_admin_router_rides_user_process_when_no_admin_token():
    names = _dispatcher_router_names(_settings(role="user"))
    assert "admin" in names


def test_admin_router_separate_when_admin_token_set():
    names = _dispatcher_router_names(_settings(role="user",
                                               admin_token=ADMIN_TOKEN))
    assert "admin" not in names, "с ADMIN_BOT_TOKEN админ живёт в своём процессе"


def test_bff_verifies_init_data_with_user_bot():
    settings = _settings()
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")

    async def _init():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    import asyncio

    asyncio.run(_init())
    app = create_app(settings, async_sessionmaker(engine,
                                                  expire_on_commit=False))
    client = TestClient(app)

    def signed(token: str) -> str:
        fields = {"auth_date": "9999999999",
                  "user": json.dumps({"id": 77, "first_name": "T"})}
        dcs = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
        secret = hmac.new(b"WebAppData", token.encode(),
                          hashlib.sha256).digest()
        fields["hash"] = hmac.new(secret, dcs.encode(),
                                  hashlib.sha256).hexdigest()
        return urlencode(fields)

    headers = {"X-Telegram-Init-Data": signed(USER_TOKEN)}
    assert client.get("/api/quota", headers=headers).status_code == 200
    bad = {"X-Telegram-Init-Data": signed(ADMIN_TOKEN)}
    assert client.get("/api/quota", headers=bad).status_code == 401
