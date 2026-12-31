"""Демо-точка входа веб-интерфейса: SQLite, пример данных, вход без Telegram.

Запуск: uvicorn calsnap.api.demo:app (из backend/).

Только для локальной проверки и закрытого превью. Боевое приложение
собирает calsnap.api.main, где этого входа нет. initData подписывается
случайным токеном процесса, который не совпадает ни с одним ботом.
Ключ распознавания (GAISK) берётся из окружения, если есть.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import os
import random
import secrets
import time
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from calsnap.api.bff import create_app
from calsnap.bot.config import Settings
from calsnap.db.models import Meal, MealItem, User
from calsnap.db.repository import Repository
from calsnap.db.session import init_db, make_engine, make_session_factory
from calsnap.vision.google import env_key

DEMO_USER_ID = 1001
DEMO_TZ = "Europe/Moscow"
WEB_DIST = Path(__file__).resolve().parents[4] / "web" / "dist"

# name, grams, kcal, protein, fat, carbs
BREAKFAST = [
    ("Oatmeal with banana and nuts", 300, 420, 14, 13, 62),
    ("Omelette with vegetables", 260, 390, 24, 27, 9),
    ("Greek yogurt with berries", 250, 280, 22, 8, 28),
    ("Avocado toast with egg", 220, 450, 18, 26, 36),
]
LUNCH = [
    ("Chicken breast with rice and salad", 420, 610, 48, 15, 68),
    ("Beef and vegetable soup, bread", 500, 540, 32, 21, 54),
    ("Salmon with potatoes", 380, 650, 38, 31, 49),
    ("Pasta with turkey and tomato sauce", 400, 680, 40, 20, 82),
]
DINNER = [
    ("Cottage cheese with apple", 280, 320, 34, 11, 24),
    ("Grilled fish with vegetables", 360, 420, 40, 17, 22),
    ("Turkey salad with olive oil", 320, 460, 35, 28, 16),
    ("Buckwheat with mushrooms", 340, 440, 16, 12, 68),
]


def _demo_token() -> str:
    """Ключ подписи демо-сессии.

    На Vercel запросы могут попадать в разные инстансы, поэтому ключ общий
    для деплоя. Секретом он быть не обязан: /api/demo/session и так выдаёт
    сессию любому, кто прошёл защиту превью.
    """
    fixed = os.getenv("CALSNAP_DEMO_TOKEN") or os.getenv("VERCEL_DEPLOYMENT_ID")
    return fixed or secrets.token_hex(32)


def sign_init_data(token: str, user_id: int) -> str:
    fields = {
        "auth_date": str(int(time.time())),
        "user": json.dumps({"id": user_id, "language_code": "en"}),
    }
    check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    fields["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


def _meal(dish: tuple, eaten_at: datetime, meal_type: str, source: str) -> Meal:
    name, grams, kcal, protein, fat, carbs = dish
    meal = Meal(
        user_id=DEMO_USER_ID, eaten_at=eaten_at, meal_type=meal_type,
        source=source, status="corrected",
        kcal_min=round(kcal * 0.9), kcal_max=round(kcal * 1.1),
        protein_g=Decimal(protein), fat_g=Decimal(fat), carbs_g=Decimal(carbs),
        alcohol_g=Decimal(0), confidence=Decimal("0.85"),
        model="demo-data", created_at=eaten_at,
    )
    meal.items.append(MealItem(name_raw=name, grams=Decimal(grams),
                               hidden=False, confidence=Decimal("0.85")))
    return meal


async def seed(factory, today: date | None = None) -> None:
    """Пример данных за 30 дней. Повторный вызов ничего не меняет."""
    async with factory() as session:
        if await session.get(User, DEMO_USER_ID) is not None:
            return
        repo = Repository(session)
        await repo.get_or_create_user(DEMO_USER_ID, lang="en", tz=DEMO_TZ)
        user = await repo.set_profile(
            DEMO_USER_ID, sex="male", birth_year=1992, height_cm=180,
            weight_kg=Decimal("84"), activity="moderate", goal="weight_loss")
        user.tariff = "pro_month"

        rng = random.Random(7)
        zone = ZoneInfo(DEMO_TZ)
        now = datetime.now(UTC)
        today = today or now.astimezone(zone).date()
        for offset in range(29, -1, -1):
            day = today - timedelta(days=offset)
            for hour, options, meal_type in (
                    (8, BREAKFAST, "breakfast"),
                    (13, LUNCH, "lunch"),
                    (19, DINNER, "dinner")):
                eaten = datetime.combine(
                    day, datetime.min.time().replace(hour=hour), zone
                ).astimezone(UTC)
                if eaten > now:
                    continue
                source = rng.choice(("photo", "photo", "text", "barcode"))
                session.add(_meal(rng.choice(options), eaten, meal_type, source))
            if offset % 2 == 0:
                kg = 84 - (29 - offset) * 0.075 + rng.uniform(-0.2, 0.2)
                await repo.add_weight(DEMO_USER_ID, round(kg, 1), today=day)
        await session.commit()


def build_demo_app(database_url: str | None = None) -> FastAPI:
    token = _demo_token()
    url = (database_url or os.getenv("CALSNAP_DEMO_DB")
           or "sqlite+aiosqlite:////tmp/calsnap-demo.db")
    settings = Settings(
        bot_token=token, user_bot_token=token, openrouter_api_key="",
        google_ai_studio_key=env_key(),
        database_url=url,
    )
    engine = make_engine(url)
    factory = make_session_factory(engine)
    app = create_app(settings, factory)

    # База готовится на первом запросе: serverless-рантайм не обязан
    # вызывать startup.
    lock = asyncio.Lock()
    ready = False

    @app.middleware("http")
    async def _prepare(request, call_next):
        nonlocal ready
        if not ready:
            async with lock:
                if not ready:
                    await init_db(engine)
                    await seed(factory)
                    ready = True
        return await call_next(request)

    @app.get("/api/demo/session")
    async def demo_session() -> dict:
        return {"init_data": sign_init_data(token, DEMO_USER_ID)}

    if WEB_DIST.is_dir():
        app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
    return app


app = build_demo_app()
