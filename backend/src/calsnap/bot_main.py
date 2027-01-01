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
from calsnap.bot.meal_handlers import build_meal_router
from calsnap.bot.onboarding import build_onboarding_router
from calsnap.bot.payment_handlers import build_payment_router
from calsnap.bot.weight_handlers import build_weight_router
from calsnap.db.repository import Repository
from calsnap.db.session import init_db, make_engine, make_session_factory
from calsnap.payments.service import default_service
from calsnap.vision.http import default_client


def build_dispatcher(settings, repo_factory, queue) -> Dispatcher:
    dp = Dispatcher()
    if settings.bot_role == "admin":
        # Инфраструктурный процесс: только админ-команды (docs/21).
        # Раньше build_admin_router был мёртвым кодом: определен, но не
        # смонтирован ни в один диспетчер - /health и /stats не работали.
        from calsnap.bot.admin_handlers import build_admin_router

        dp.include_router(build_admin_router(settings, repo_factory))
        return dp
    # Пользовательский процесс: админ-команды едут на том же боте, если
    # ADMIN_BOT_TOKEN не задан (гость по ADMIN_IDS), иначе - отдельный
    # процесс с bot_role=admin.
    # Онбординг идёт первым: он владеет /start и своими состояниями, иначе
    # кнопки настройки уходят в разбор еды.
    dp.include_router(build_onboarding_router(settings, repo_factory))
    dp.include_router(build_router(settings, queue, repo_factory))
    dp.include_router(build_weight_router(repo_factory))
    if not settings.admin_bot_token:
        from calsnap.bot.admin_handlers import build_admin_router

        dp.include_router(build_admin_router(settings, repo_factory))
    return dp


def _bot_token_for_role(settings) -> str:
    if settings.bot_role == "admin" and settings.admin_bot_token:
        return settings.admin_bot_token
    return settings.user_bot_token or settings.bot_token


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = load_settings()
    bot = Bot(token=_bot_token_for_role(settings))
    redis = await create_pool(RedisSettings.from_dsn(settings.redis_url))
    engine = make_engine(settings.database_url)
    await init_db(engine)
    factory = make_session_factory(engine)

    @asynccontextmanager
    async def repo_factory():
        async with factory() as session:
            yield Repository(session)
            await session.commit()

    @asynccontextmanager
    async def payment_service_factory():
        async with factory() as session:
            # Решение 2026-11-12 (карточка t_83271a77, Q5(a)): по
            # умолчанию только Stars; TON/Cryptomus включаются
            # флагами TON_ENABLE / CRYPTOMUS_ENABLE в default_service.
            yield default_service(Repository(session))
            await session.commit()

    try:
        dp = build_dispatcher(settings, repo_factory, redis)
        dp.include_router(build_payment_router(settings, payment_service_factory))
        dp.include_router(build_meal_router(settings, repo_factory,
                                            default_client()))
        await dp.start_polling(bot, redis=redis, settings=settings)
    finally:
        await redis.close()
        await engine.dispose()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
