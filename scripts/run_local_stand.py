"""Локальный стенд CalSnap без Docker: SQLite + Redis-free режим.

Зачем: Docker daemon на машине заказщика зависает на удалении
контейнеров (Windows/WSL2), а проверить бота нужно сейчас. Модель
данных одна и та же, SQLite для стенда допустима (см. docs/06:
"SQLite только для dev").

Запуск:
    python scripts/run_local_stand.py

Требования: aiogram, sqlalchemy (уже установлены), Google ключ в .env.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "src"))

DB_PATH = ROOT / "var" / "calsnap.sqlite3"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{DB_PATH.as_posix()}"
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")


def load_dotenv() -> None:
    """Загрузка .env в окружение (бот читает настройки из env)."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    text = env_file.read_text(encoding="utf-8-sig")   # utf-8-sig убирает BOM
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


load_dotenv()


async def main() -> int:
    from sqlalchemy.ext.asyncio import create_async_engine

    from calsnap.bot_main import build_dispatcher
    from calsnap.bot.config import load_settings
    from calsnap.bot.meal_handlers import build_meal_router
    from calsnap.bot.payment_handlers import build_payment_router
    from calsnap.db.models import Base
    from calsnap.db.repository import Repository
    from calsnap.db.session import make_session_factory
    from calsnap.vision.http import default_client

    settings = load_settings()
    engine = create_async_engine(os.environ["DATABASE_URL"])
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = make_session_factory(engine)

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def repo_factory():
        async with factory() as session:
            yield Repository(session)
            await session.commit()

    queue = _LocalQueue()

    dp = build_dispatcher(settings, repo_factory, queue)

    from calsnap.payments.service import default_service

    @asynccontextmanager
    async def payment_service_factory():
        async with factory() as session:
            yield default_service(Repository(session))
            await session.commit()

    dp.include_router(build_payment_router(settings, payment_service_factory))
    dp.include_router(build_meal_router(settings, repo_factory,
                                        default_client()))

    print(f"stand DB: {DB_PATH}")
    print(f"vision provider: {settings.vision_provider} "
          f"({settings.google_vision_model})")
    bot = Bot(token=settings.bot_token)
    me = await bot.get_me()
    print(f"bot: @{me.username} (polling)")
    print("Ctrl+C to stop")
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()
    return 0


# arq-клиент: локально просто складываем задачи в память
class _LocalQueue:
    def __init__(self) -> None:
        self.jobs: list[dict] = []

    async def enqueue_job(self, name: str, **kwargs) -> None:
        self.jobs.append({"name": name, **kwargs})
        print(f"[queue] {name}: {kwargs}")


if __name__ == "__main__":
    from aiogram import Bot

    raise SystemExit(asyncio.run(main()))
