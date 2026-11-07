"""Сквозной тест онбординга: 5 шагов без падений, тексты на языке.

Фиксирует регрессию: шаг активности падал с KeyError (не было ключей
activity_* в i18n), а половина строк не локализовалась.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from aiogram import Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods.base import TelegramMethod
from aiogram.types import CallbackQuery, Chat, Message, Update, User
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from calsnap.bot.config import Settings
from calsnap.bot.handlers import build_router
from calsnap.bot.i18n import KEYS_RU, KEYS_EN
from calsnap.bot.onboarding import build_onboarding_router, Onboarding
from calsnap.bot.meal_handlers import build_meal_router
from calsnap.db.models import Base
from calsnap.db.repository import Repository


class StubBot:
    def __init__(self) -> None:
        self.calls: list[TelegramMethod] = []
        self.id = 777                     # aiogram 3.31 читает bot.id

    @property
    def bot(self):
        return self

    async def __call__(self, method: TelegramMethod, timeout=None):
        self.calls.append(method)
        if type(method).__name__ == "SendInvoice":
            return None
        if type(method).__name__ == "AnswerPreCheckoutQuery":
            return True
        chat_id = getattr(method, "chat_id", 777)
        return Message.model_construct(
            message_id=1, date=datetime.now(UTC),
            chat=Chat(id=chat_id, type="private"),
            from_user=User(id=777, is_bot=True, first_name="bot"),
            text=getattr(method, "text", None))

    async def get_file(self, file_id, **kwargs):
        from aiogram.types import File
        return File.model_construct(file_id=file_id, file_unique_id="u",
                                    file_path="p/x.jpg")

    async def download_file(self, path, destination=None, **kwargs):
        return None

    def texts(self) -> list[str]:
        out = []
        for call in self.calls:
            text = getattr(call, "text", None)
            if text:
                out.append(text)
        return out


def make_message(text: str, uid: int = 777,
                 lang: str | None = "ru") -> Message:
    return Message.model_construct(
        message_id=1, date=datetime.now(UTC),
        chat=Chat(id=uid, type="private"),
        from_user=User(id=uid, is_bot=False, first_name="T",
                      language_code=lang),
        text=text)


@pytest.fixture()
async def stack():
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

    settings = Settings(bot_token="1:X", openrouter_api_key="k",
                        database_url="sqlite+aiosqlite:///:memory:",
                        redis_url="redis://localhost:6379/0")
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(build_onboarding_router(settings, repo_factory))
    dp.include_router(build_router(settings, None, repo_factory))
    dp.include_router(build_meal_router(settings, repo_factory, None))
    yield dp, repo_factory
    await engine.dispose()


@pytest.mark.asyncio
async def test_full_onboarding_flow_ru(stack):
    dp, repo_factory = stack
    bot = StubBot()
    steps = ["/start", "Снизить вес", "Мужской", "30 180 80",
             "Сидячий", "Согласен"]
    for i, text in enumerate(steps):
        await dp.feed_update(bot, Update(update_id=i + 1,
                                         message=make_message(text)))
    texts = "\n".join(bot.texts())
    assert "Какая у тебя цель" in texts
    assert "Напиши: возраст" in texts
    assert "Какой уровень активности" in texts
    assert "Норма примерно" in texts          # финал пройден
    async with repo_factory() as repo:
        user = await repo.get_or_create_user(777)
        assert user.norm_kcal == 1816          # male 30/180/80 sedentary loss
        assert user.consent_pd_at is not None


@pytest.mark.asyncio
async def test_full_onboarding_flow_en(stack):
    dp, repo_factory = stack
    bot = StubBot()
    steps = ["/start", "Lose weight", "Female", "25 165 60",
             "Light", "Agree"]
    for i, text in enumerate(steps):
        await dp.feed_update(bot, Update(update_id=i + 1,
                                         message=make_message(text, lang="en")))
    texts = "\n".join(bot.texts())
    assert "What is your goal" in texts
    assert "What is your activity level" in texts
    assert "Your norm is about" in texts


@pytest.mark.asyncio
async def test_onboarding_goal_not_parsed_as_meal(stack):
    """Регрессия заказщика: кнопка цели не должна уходить в парсер еды."""
    dp, _ = stack
    bot = StubBot()
    await dp.feed_update(bot, Update(update_id=1,
                                     message=make_message("/start")))
    await dp.feed_update(bot, Update(update_id=2,
                                     message=make_message("Снизить вес")))
    texts = "\n".join(bot.texts())
    assert "Не разобрал" not in texts
    assert "Твой пол" in texts


@pytest.mark.asyncio
async def test_i18n_keys_present_both_languages():
    missing_ru = KEYS_EN - KEYS_RU
    missing_en = KEYS_RU - KEYS_EN
    assert not missing_ru, f"нет в RU: {sorted(missing_ru)}"
    assert not missing_en, f"нет в EN: {sorted(missing_en)}"
    for key in ("activity_sedentary", "activity_light", "activity_moderate",
                "activity_high", "onboarding_params", "consent_agree"):
        assert key in KEYS_RU, key
        assert key in KEYS_EN, key
