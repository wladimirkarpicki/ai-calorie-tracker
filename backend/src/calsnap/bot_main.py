"""Точка входа бота: long polling или webhook (docs/06)."""

from __future__ import annotations

import asyncio
import logging
import os

from aiogram import Bot, Dispatcher
from arq import ArqRedis, create_pool
from arq.connections import RedisSettings

from calsnap.bot.config import load_settings
from calsnap.bot.handlers import build_router


def build_dispatcher(settings, repo, queue) -> Dispatcher:
    dp = Dispatcher()
    dp.include_router(build_router(settings, queue, repo))
    return dp


async def _repo_stub():
    """Заглушка репозитория до подключения БД (этап 6, docs/08)."""
    raise NotImplementedError("repo реализуется в db/session.py на неделе 1-2")


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = load_settings()
    bot = Bot(token=settings.bot_token)
    redis = await create_pool(RedisSettings.from_url(settings.redis_url))
    try:
        dp = build_dispatcher(settings, await _repo_stub(), redis)
        if settings.use_webhook and settings.webhook_base_url:
            await bot.set_webhook(
                f"{settings.webhook_base_url}/webhook",
                drop_pending_updates=True,
            )
            # webhook-режим требует веб-сервер (uvicorn + aiohttp handler)
            raise NotImplementedError("webhook-режим подключается на этом же сервере")
        await dp.start_polling(bot, redis=redis, settings=settings)
    finally:
        await redis.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
