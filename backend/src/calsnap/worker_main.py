"""Точка входа worker-а (arq): фото, голос, cron-сверка платежей.

Сверка платежей идёт двумя путями: фоновая задача на старте и cron
раз в 5 минут (на случай, если фоновую задачу потеряли при рестарте).
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from arq import Worker
from arq import cron as arq_cron
from arq.connections import RedisSettings

from calsnap.bot.config import load_settings
from calsnap.payments.reconcile import reconcile_loop, reconcile_once
from calsnap.reminders_job import reminders_job
from calsnap.worker import analyze_photo, analyze_voice

logger = logging.getLogger(__name__)

RECONCILE_MINUTES = frozenset(range(0, 60, 5))
REMINDER_MINUTES = {0, 15, 30, 45}


def _bot_token_for_worker(settings) -> str:
    """Токен бота заданий worker-а.

    Карточки приёмов, напоминания и скачивание файлов адресованы
    пользователям - значит пользовательский бот. ADMIN_BOT_TOKEN здесь
    не при чём: админ-команды живут в bot_main (docs/21). На дев-стенде
    USER_BOT_TOKEN не задан - фолбэк на BOT_TOKEN.
    """
    return settings.user_bot_token or settings.bot_token


async def startup(ctx) -> None:
    logging.basicConfig(level=logging.INFO)
    ctx["settings"] = load_settings()
    from aiogram import Bot

    from calsnap.db.repository import Repository
    from calsnap.db.session import make_engine, make_session_factory
    from calsnap.vision.http import default_client

    settings = ctx["settings"]
    engine = make_engine(settings.database_url)
    ctx["engine"] = engine
    factory = make_session_factory(engine)
    ctx["factory"] = factory

    # Задания читают эти ключи на первой строке (worker.py, reminders_job.py).
    # Без них analyze_photo/analyze_voice и reminders_job падали с KeyError:
    # прогресс-сообщение не редактировалось, приём не писался.
    ctx["bot"] = Bot(token=_bot_token_for_worker(settings))
    # Аварийный контур vision (analyze_image в цепочке OpenRouter) ждёт
    # синхронный HttpClient: post(url, ...) -> .status/.json(). httpx здесь
    # не подходит: AsyncClient протокол не реализует, а в образе worker-а
    # httpx и нет вовсе (dev-зависимость для TestClient).
    ctx["http_client"] = default_client()

    @asynccontextmanager
    async def repo_factory():
        async with factory() as session:
            yield Repository(session)
            await session.commit()

    ctx["repo_factory"] = repo_factory
    ctx["reconcile_task"] = asyncio.create_task(reconcile_loop(ctx["factory"]))


async def shutdown(ctx) -> None:
    task = ctx.get("reconcile_task")
    if task:
        task.cancel()
    bot = ctx.get("bot")
    if bot is not None:
        # Закрываем aiohttp-сессию aiogram: иначе connector остаётся висеть
        # до перезапуска контейнера.
        await bot.session.close()
    engine = ctx.get("engine")
    if engine is not None:
        await engine.dispose()


async def reconcile_job(ctx) -> dict:
    """Cron: сверка платежей + очистка просроченных ссылок на фото."""
    stats = await reconcile_once(ctx["factory"])
    async with ctx["factory"]() as repo:
        purged = await repo.purge_expired_photos()
        await repo.session.commit()
    if purged:
        logger.info("photo links purged: %s", purged)
    stats["photos_purged"] = purged
    return stats


def build_worker(redis_url: str) -> Worker:
    return Worker(
        functions=[analyze_photo, analyze_voice, reconcile_job,
                   reminders_job],
        redis_settings=RedisSettings.from_url(redis_url),
        on_startup=startup,
        on_shutdown=shutdown,
        cron_jobs=[
            arq_cron(reconcile_job, minute=set(RECONCILE_MINUTES)),
            arq_cron(reminders_job, minute=set(REMINDER_MINUTES)),
        ],
        max_jobs=8,
        job_timeout=120,
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    worker = build_worker(os.getenv("REDIS_URL", "redis://redis:6379/0"))
    worker.run()
