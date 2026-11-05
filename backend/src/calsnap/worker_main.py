"""Точка входа worker-а (arq)."""

from __future__ import annotations

import logging

from arq import Worker

from calsnap.bot.config import load_settings
from calsnap.worker import WorkerSettings, analyze_photo


async def startup(ctx) -> None:
    logging.basicConfig(level=logging.INFO)
    ctx["settings"] = load_settings()


class WorkerConfig:
    functions = [analyze_photo]
    redis_settings = None  # задаётся на старте через env REDIS_URL
    on_startup = startup


def build_worker(redis_url: str) -> Worker:
    from arq.connections import RedisSettings
    settings = load_settings()
    return Worker(
        functions=[analyze_photo],
        redis_settings=RedisSettings.from_url(redis_url),
        on_startup=startup,
        max_jobs=8,
        job_timeout=90,
    )


if __name__ == "__main__":
    import os

    logging.basicConfig(level=logging.INFO)
    worker = build_worker(os.getenv("REDIS_URL", "redis://redis:6379/0"))
    worker.run()
