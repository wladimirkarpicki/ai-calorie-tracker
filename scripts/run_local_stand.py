"""Локальный стенд CalSnap без Docker: SQLite + синхронный worker.

Зачем: Docker daemon на машине заказщика зависает на удалении
контейнеров, а бота нужно проверить сейчас. Модель данных одна и та
же, SQLite для стенда допустима (см. docs/06).

Важно: очередь здесь СИНХРОННАЯ - задачу (фото/голос) выполняет тот
же процесс сразу. В проде это arq worker (docs/06), здесь иначе
(один процесс). Логика задачи общая: calsnap.worker.

Запуск:
    python scripts/run_local_stand.py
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


def load_dotenv() -> None:
    """Загрузка .env в окружение (bot читает настройки из env)."""
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    # utf-8-sig убирает BOM, из-за которого ломался BOT_TOKEN
    text = env_file.read_text(encoding="utf-8-sig")
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


load_dotenv()


def _expected_columns() -> set[str]:
    """Колонки users из моделей (source of truth)."""
    import sys as _sys

    _sys.path.insert(0, str(ROOT / "backend" / "src"))
    from calsnap.db.models import User

    return {c.name for c in User.__table__.columns}


def _actual_columns(db_path: Path) -> set[str]:
    import sqlite3

    con = sqlite3.connect(db_path)
    try:
        return {r[1] for r in con.execute("PRAGMA table_info(users)")}
    finally:
        con.close()


def ensure_schema() -> None:
    """Схема стенда = те же Alembic-миграции, что и в проде.

    Баг 07.11.2026: create_all создаёт таблицы без alembic_version,
    и новые колонки (reminders) не появлялись - бот перестал отвечать
    на /start. Лечение: гоняем alembic; если в старой базе колонок нет,
    удаляем dev-базу и создаём миграциями с нуля (dev-данные).
    """
    import subprocess
    import sys

    db = ROOT / "var" / "calsnap.sqlite3"
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "backend" / "src")
    env["DATABASE_URL"] = f"sqlite+aiosqlite:///{db.as_posix()}"
    expected = _expected_columns()

    if db.exists() and not expected <= _actual_columns(db):
        print("schema drift detected, rebuilding dev database", flush=True)
        db.unlink()

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT / "backend", env=env, capture_output=True, timeout=300)
    if result.returncode != 0 or not expected <= _actual_columns(db):
        raise RuntimeError(f"migrations failed: {result.stderr.decode()[:300]}")
    print(f"schema OK: {len(_actual_columns(db))} columns", flush=True)


ensure_schema()


class LocalQueue:
    """Очередь стенда: выполняет задачу сразу в этом же процессе."""

    def __init__(self, bot, settings, repo_factory,
                 http_client) -> None:
        self.bot = bot
        self.settings = settings
        self.repo_factory = repo_factory
        self.http_client = http_client

    async def enqueue_job(self, name: str, **kwargs) -> None:
        ctx = {
            "bot": self.bot,
            "settings": self.settings,
            "repo_factory": self.repo_factory,
            "http_client": self.http_client,
        }
        try:
            if name == "analyze_photo":
                from calsnap.worker import analyze_photo

                await analyze_photo(ctx, **kwargs)
            elif name == "analyze_voice":
                from calsnap.worker import analyze_voice

                await analyze_voice(ctx, **kwargs)
            else:
                print(f"[queue] unknown job: {name}", flush=True)
        except Exception as exc:
            print(f"[queue] {name} failed: {exc}", flush=True)
            try:
                await self.bot.edit_message_text(
                    chat_id=kwargs["chat_id"],
                    message_id=kwargs["message_id"],
                    text="Не получилось обработать. Попробуй ещё раз или "
                         "напиши текстом.")
            except Exception:
                pass


async def main() -> int:
    from contextlib import asynccontextmanager

    from aiogram import Bot

    from calsnap.bot_main import build_dispatcher
    from calsnap.bot.config import load_settings
    from calsnap.bot.meal_handlers import build_meal_router
    from calsnap.bot.onboarding import build_onboarding_router
    from calsnap.bot.payment_handlers import build_payment_router
    from calsnap.bot.weight_handlers import build_weight_router
    from calsnap.db.models import Base
    from calsnap.db.repository import Repository
    from calsnap.db.session import make_session_factory
    from calsnap.payments.service import default_service
    from calsnap.vision.http import default_client
    from sqlalchemy.ext.asyncio import create_async_engine

    settings = load_settings()
    engine = create_async_engine(os.environ["DATABASE_URL"])
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = make_session_factory(engine)

    @asynccontextmanager
    async def repo_factory():
        async with factory() as session:
            yield Repository(session)
            await session.commit()

    # Тикет-фёрст для стенда: пользовательский бот по умолчанию
    # (BLK-7). Роль admin поднимает инфраструктурного (BOT_TOKEN)
    # отдельным запуском с BOT_ROLE=admin.
    from calsnap.bot_main import _bot_token_for_role

    bot = Bot(token=_bot_token_for_role(settings))
    queue = LocalQueue(bot, settings, repo_factory, default_client())

    dp = build_dispatcher(settings, repo_factory, queue)
    # онбординг ПЕРВЫМ: перехватывает состояния до meal-роутера
    dp.include_router(build_onboarding_router(settings, repo_factory))

    @asynccontextmanager
    async def payment_service_factory():
        async with factory() as session:
            yield default_service(Repository(session))
            await session.commit()

    dp.include_router(build_payment_router(settings, payment_service_factory))
    dp.include_router(build_weight_router(repo_factory))
    dp.include_router(build_meal_router(settings, repo_factory,
                                        default_client()))

    me = await bot.get_me()
    print(f"stand DB: {DB_PATH}", flush=True)
    print(f"vision provider: {settings.vision_provider} "
          f"({settings.google_vision_model})", flush=True)
    print(f"bot: @{me.username} (polling, queue: sync)", flush=True)
    print("Ctrl+C to stop", flush=True)
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
