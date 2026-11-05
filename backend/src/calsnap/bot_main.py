"""Точка входа бота: long polling, worker-контур и сессии к БД."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from aiogram import Bot, Dispatcher
from arq import create_pool
from arq.connections import RedisSettings

from calsnap.bot.config import load_settings
from calsnap.bot.handlers import build_router
from calsnap.db.repository import Repository
from calsnap.db.session import init_db, make_engine, make_session_factory


def build_dispatcher(settings, repo_factory, queue) -> Dispatcher:
    dp = Dispatcher()
    dp.include_router(build_router(settings, queue, repo_factory))
    return dp


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = load_settings()
    bot = Bot(token=settings.bot_token)
    redis = await create_pool(RedisSettings.from_url(settings.redis_url))
    engine = make_engine(settings.database_url)
    await init_db(engine)
    factory = make_session_factory(engine)

    @asynccontextmanager
    async def repo_factory():
        async with factory() as session:
            yield Repository(session)
            await session.commit()

    try:
        dp = build_dispatcher(settings, repo_factory, redis)
        await dp.start_polling(bot, redis=redis, settings=settings)
    finally:
        await redis.close()
        await engine.dispose()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
