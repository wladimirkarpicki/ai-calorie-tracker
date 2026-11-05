"""Диалоговые тесты бота (aiogram 3.x, MockedBot).

Покрывают US-1 (частично), US-7, US-3 (callbacks) из docs/04.
Запуск: pytest в CI (aiogram в зависимостях), локально без aiogram
папка tests/pytest не запускается.

Паттерн из документации aiogram: MockedBot фиксирует исходящие
сообщения, feed_update возвращает результат хендлера.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

import pytest
from aiogram import Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.test_utils.mocked_bot import MockedBot
from aiogram.types import CallbackQuery, Chat, Message, Update, User
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from calsnap.bot.config import Settings
from calsnap.bot.handlers import build_router
from calsnap.core.digest import parse_digest
from calsnap.db.models import Base
from calsnap.db.repository import Repository

SETTINGS = Settings(
    bot_token="123:TEST",
    openrouter_api_key="sk-or-test",
    database_url="sqlite+aiosqlite:///:memory:",
    redis_url="redis://localhost:6379/0",
)

USER_ID = 42


class FakeQueue:
    def __init__(self) -> None:
        self.jobs: list[dict] = []

    async def enqueue_job(self, name: str, **kwargs) -> None:
        self.jobs.append({"name": name, **kwargs})


def make_user(uid: int) -> User:
    return User(id=uid, is_bot=False, first_name="Test")


def make_message(uid: int, text: str | None = None,
                 photo=None) -> Message:
    return Message(
        message_id=1, date=0, chat=Chat(id=uid, type="private"),
        from_user=make_user(uid), text=text, photo=photo,
    )


def message_update(text: str | None = None, uid: int = USER_ID) -> Update:
    return Update(update_id=1, message=make_message(uid, text))


def photo_update(uid: int = USER_ID) -> Update:
    from aiogram.types import PhotoSize

    sizes = [
        PhotoSize(file_id="file_id_small", file_unique_id="u1",
                  width=90, height=90),
        PhotoSize(file_id="file_id_large", file_unique_id="u2",
                  width=1280, height=960),
    ]
    return Update(update_id=2, message=make_message(uid, photo=sizes))


def callback_update(data: str, uid: int = USER_ID) -> Update:
    cb = CallbackQuery(id="1", from_user=make_user(uid), chat_instance="1",
                       data=data, message=make_message(uid, "card"))
    return Update(update_id=3, callback_query=cb)


GOOD_DIGEST = {
    "dish": "Плов с курицей",
    "total_grams": 320,
    "confidence": 0.72,
    "items": [
        {"name": "рис отварной", "grams": 180, "confidence": 0.8},
        {"name": "курица", "grams": 90, "confidence": 0.7},
    ],
    "alcohol_grams": 0,
    "range_pct": 15,
}


@pytest.fixture()
async def stack():
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def repo_factory():
        async with factory() as session:
            repo = Repository(session)
            yield repo
            await session.commit()

    dp = Dispatcher(storage=MemoryStorage())
    queue = FakeQueue()
    dp.include_router(build_router(SETTINGS, queue, repo_factory))
    yield dp, queue, repo_factory
    await engine.dispose()


async def fill_meals(repo_factory, count: int = 5) -> None:
    digest = parse_digest(GOOD_DIGEST)
    async with repo_factory() as repo:
        for _ in range(count):
            await repo.save_meal_from_digest(USER_ID, digest, "test:free")


@pytest.mark.asyncio
async def test_start(stack):
    dp, _, _ = stack
    bot = MockedBot()
    result = await dp.feed_update(bot, message_update("/start"))
    assert result is not None
    assert "Пришли фото еды" in result.message.text


@pytest.mark.asyncio
async def test_photo_enqueues_job(stack):
    dp, queue, _ = stack
    bot = MockedBot()
    await dp.feed_update(bot, message_update("/start"))
    await dp.feed_update(bot, photo_update())
    assert len(queue.jobs) == 1
    job = queue.jobs[0]
    assert job["name"] == "analyze_photo"
    assert job["file_id"] == "file_id_large"


@pytest.mark.asyncio
async def test_limit_shows_paywall(stack):
    dp, _, repo_factory = stack
    await fill_meals(repo_factory, 5)
    bot = MockedBot()
    result = await dp.feed_update(bot, photo_update())
    assert "лимит" in result.message.text.lower()
    assert "199" in result.message.text


@pytest.mark.asyncio
async def test_today_command_renders_summary(stack):
    dp, _, repo_factory = stack
    await fill_meals(repo_factory, 2)
    bot = MockedBot()
    result = await dp.feed_update(bot, message_update("Сегодня"))
    assert "Съедено" in result.message.text


@pytest.mark.asyncio
async def test_meal_half_scales(stack):
    dp, _, repo_factory = stack
    await fill_meals(repo_factory, 1)
    bot = MockedBot()
    async with repo_factory() as repo:
        before_eaten = (await repo.today_payload(USER_ID, "ru"))["eaten"]
    await dp.feed_update(bot, callback_update("meal:half"))
    async with repo_factory() as repo:
        after_eaten = (await repo.today_payload(USER_ID, "ru"))["eaten"]
    assert after_eaten < before_eaten
