"""Точка входа worker-а (arq): фото, голос, cron-сверка платежей.

Сверка платежей идёт двумя путями: фоновая задача на старте и cron
раз в 5 минут (на случай, если фоновую задачу потеряли при рестарте).
"""

from __future__ import annotations

import asyncio
import logging
import os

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


async def startup(ctx) -> None:
    logging.basicConfig(level=logging.INFO)
    ctx["settings"] = load_settings()
    from calsnap.db.session import make_engine, make_session_factory

    engine = make_engine(ctx["settings"].database_url)
    ctx["engine"] = engine
    ctx["factory"] = make_session_factory(engine)
    ctx["reconcile_task"] = asyncio.create_task(reconcile_loop(ctx["factory"]))


async def shutdown(ctx) -> None:
    task = ctx.get("reconcile_task")
    if task:
        task.cancel()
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
