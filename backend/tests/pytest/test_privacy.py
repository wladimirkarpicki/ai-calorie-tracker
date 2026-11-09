"""Диалоговый тест /privacy: короткая заметка до публикации, полная
политика после (BLK-9, docs/19 задача 4). Язык берётся из профиля.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from aiogram import Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods.base import TelegramMethod
from aiogram.types import Chat, Message, Update, User
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.bot.config import Settings
from calsnap.bot.handlers import build_router
from calsnap.bot.onboarding import build_onboarding_router
from calsnap.db.models import Base
from calsnap.db.repository import Repository


class StubBot:
    def __init__(self) -> None:
        self.calls: list[TelegramMethod] = []
        self.id = 777

    @property
    def bot(self):
        return self

    async def __call__(self, method: TelegramMethod, timeout=None):
        self.calls.append(method)
        chat_id = getattr(method, "chat_id", 777)
        return Message.model_construct(
            message_id=1, date=datetime.now(UTC),
            chat=Chat(id=chat_id, type="private"),
            from_user=User(id=777, is_bot=True, first_name="bot"),
            text=getattr(method, "text", None))

    def texts(self) -> list[str]:
        return [c.text for c in self.calls if getattr(c, "text", None)]


def make_message(text: str, uid: int = 777,
                 lang: str | None = "ru") -> Message:
    return Message.model_construct(
        message_id=1, date=datetime.now(UTC),
        chat=Chat(id=uid, type="private"),
        from_user=User(id=uid, is_bot=False, first_name="T",
                       language_code=lang),
        text=text)


async def make_stack(settings: Settings):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def repo_factory():
        async with factory() as session:
            yield Repository(session)
            await session.commit()

    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(build_onboarding_router(settings, repo_factory))
    dp.include_router(build_router(settings, None, repo_factory))
    return dp, repo_factory, engine


PUBLISHED = Settings(
    bot_token="1:X", openrouter_api_key="k",
    database_url="sqlite+aiosqlite:///:memory:",
    redis_url="redis://localhost:6379/0",
    privacy_published=True, privacy_operator="ИП Ромашка И.И., ИНН 7701011000",
    privacy_contact="privacy@calsnap.example", privacy_location="Россия",
    privacy_providers="Google AI Studio", privacy_transborder="не осуществляется")

DRAFT = Settings(bot_token="1:X", openrouter_api_key="k",
                 database_url="sqlite+aiosqlite:///:memory:",
                 redis_url="redis://localhost:6379/0")


@pytest.mark.asyncio
async def test_privacy_draft_before_publishing():
    dp, repo_factory, engine = await make_stack(DRAFT)
    try:
        bot = StubBot()
        await dp.feed_update(bot, Update(update_id=1,
                                         message=make_message("/privacy")))
        texts = "\n".join(bot.texts())
        assert "готовится" in texts
        assert "ИП Ромашка" not in texts
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_privacy_full_after_publishing():
    dp, repo_factory, engine = await make_stack(PUBLISHED)
    try:
        bot = StubBot()
        await dp.feed_update(bot, Update(update_id=1,
                                         message=make_message("/privacy")))
        texts = "\n".join(bot.texts())
        assert "ИП Ромашка И.И., ИНН 7701011000" in texts
        assert "privacy@calsnap.example" in texts
        assert "/delete_me" in texts
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_privacy_follows_user_language():
    dp, repo_factory, engine = await make_stack(PUBLISHED)
    try:
        bot = StubBot()
        # профиль на EN: запоминаем язык до команды
        async with repo_factory() as repo:
            await repo.get_or_create_user(777, lang="en")
            repo.remember_lang(777, "en")
            await repo.session.commit()
        await dp.feed_update(bot, Update(update_id=1, message=make_message(
            "/privacy", lang="en")))
        texts = "\n".join(bot.texts())
        assert "personal data processing policy" in texts
        assert "Политика CalSnap" not in texts      # не RU-каталог
        assert "/delete_me" in texts
    finally:
        await engine.dispose()
