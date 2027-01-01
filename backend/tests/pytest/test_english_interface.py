"""EN-пользователь не должен видеть русский текст ни на одном шаге.

Найдено в живом Telegram 01.01.2027: интерфейс английский, а карточка
разбора текста пришла как "Оценка: ... ккал" - строка жила в хендлере,
а не в i18n. Здесь EN-пользователь проходит бота целиком, и любая
кириллица в ответах или кнопках роняет тест.
"""

from __future__ import annotations

import json
import re
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from aiogram import Bot
from aiogram.types import CallbackQuery, Chat, Message, SuccessfulPayment, Update, User
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.bot import i18n
from calsnap.bot import meal_handlers as mh
from calsnap.bot.config import Settings
from calsnap.bot.handlers import main_keyboard
from calsnap.bot.meal_handlers import build_meal_router
from calsnap.bot.payment_handlers import build_payment_router
from calsnap.bot_main import build_dispatcher
from calsnap.core.barcode import UNNAMED, Product
from calsnap.core.digest import parse_digest
from calsnap.db.models import Base
from calsnap.db.repository import Repository
from calsnap.vision.prompt import load_system_prompt

USER = User(id=77, is_bot=False, first_name="Test", language_code="en")
CHAT = Chat(id=77, type="private")
NOW = datetime(2027, 1, 1, tzinfo=UTC)
CYRILLIC = re.compile("[а-яА-ЯёЁ]")


class RecordingBot(Bot):
    def __init__(self) -> None:
        super().__init__(token="123456:AAHfake")
        self.sent: list[str] = []

    async def __call__(self, method, request_timeout=None):
        self.sent.append(json.dumps(
            method.model_dump(exclude_none=True, exclude_defaults=True,
                              warnings=False),
            ensure_ascii=False, default=str))
        return Message(message_id=900, date=NOW, chat=CHAT, text="stub")


class NoQueue:
    async def enqueue_job(self, name: str, **kwargs) -> None:
        return None


@pytest.fixture()
async def client(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def repo_factory():
        async with factory() as session:
            yield Repository(session)
            await session.commit()

    async def fake_parse(**kwargs):
        return parse_digest({
            "dish": "Oatmeal with banana", "total_grams": 350,
            "confidence": 0.8, "range_pct": 15,
            "items": [{"name": "oatmeal", "grams": 250, "confidence": 0.8},
                      {"name": "banana", "grams": 100, "confidence": 0.8}]})

    def fake_lookup(self, barcode):
        return Product(barcode=barcode, name=UNNAMED, brand="",
                       kcal_100g=50.0, protein_100g=3.0, fat_100g=2.0,
                       carbs_100g=5.0, source="off", serving_grams=200)

    async def apply_event(event):
        return "paid" if event.reference == "known" else "unknown"

    @asynccontextmanager
    async def payments():
        yield SimpleNamespace(apply_event=apply_event)

    monkeypatch.setattr(mh, "parse_text_meal", fake_parse)
    monkeypatch.setattr(mh.BarcodeLookup, "lookup", fake_lookup)

    settings = Settings(bot_token="123456:AAHfake", openrouter_api_key="k",
                        database_url="sqlite+aiosqlite:///:memory:",
                        redis_url="redis://localhost:6379/0")
    dp = build_dispatcher(settings, repo_factory, NoQueue())
    dp.include_router(build_payment_router(settings, payments))
    dp.include_router(build_meal_router(settings, repo_factory, None))
    bot = RecordingBot()
    counter = iter(range(1, 1000))

    async def feed(**kwargs) -> list[str]:
        before = len(bot.sent)
        await dp.feed_update(bot, Update(update_id=next(counter), **kwargs))
        return bot.sent[before:]

    async def say(text=None, **extra):
        return await feed(message=Message(
            message_id=1, date=NOW, chat=CHAT, from_user=USER, text=text,
            **extra))

    async def press(data):
        return await feed(callback_query=CallbackQuery(
            id="1", from_user=USER, chat_instance="1", data=data,
            message=Message(message_id=5, date=NOW, chat=CHAT, text="card")))

    yield SimpleNamespace(say=say, press=press)
    await engine.dispose()


def _check(step: str, replies: list[str]) -> None:
    assert replies, f"{step}: бот промолчал"
    for reply in replies:
        assert not CYRILLIC.search(reply), f"{step}: {reply}"


@pytest.mark.asyncio
async def test_english_user_sees_no_russian(client):
    for text in ("/start", "Lose weight", "Male", "30 180 80", "Sedentary",
                 "Agree", "/advice", "/weight", "/trend", "/week",
                 "oatmeal with banana"):
        _check(text, await client.say(text))
    for data in ("text:edit", "text:done"):
        _check(data, await client.press(data))
    _check("barcode", await client.say("4600000000017"))
    _check("bc", await client.press("bc:4600000000017:200"))
    for text in ("/menu", "/week", "Week", "Weight", "/advice", "/repeat",
                 "/weight 80", "/weight abc", "/weight 5", "/trend",
                 "/reminders", "/reminders on", "/reminders 13:30",
                 "/reminders x", "/reminders off", "/privacy",
                 "/paysupport", "/tariff"):
        _check(text, await client.say(text))
    for reference in ("known", "other"):
        _check(f"payment {reference}", await client.say(
            successful_payment=SuccessfulPayment(
                currency="XTR", total_amount=1, invoice_payload=reference,
                telegram_payment_charge_id="t",
                provider_payment_charge_id="p")))


@pytest.mark.asyncio
async def test_every_menu_button_answers(client):
    """Кнопки Statistics и Profile были в меню, но бот на них молчал."""
    await client.say("/start")
    buttons = [b.text for row in main_keyboard("en").keyboard for b in row]
    for when in ("empty diary", "after a meal"):
        for text in ("Lose weight", "Male", "30 180 80", "Sedentary",
                     "Agree"):
            if when == "empty diary":
                await client.say(text)
        for button in buttons:
            _check(f"{button}, {when}", await client.say(button))
        await client.say("oatmeal with banana")
        await client.press("text:done")
    stats = " ".join(await client.say("Statistics"))
    assert "Logged days: 1, in goal: 1" in stats
    profile = " ".join(await client.say("Profile"))
    assert "Goal: Lose weight" in profile and "1816 kcal" in profile
    assert "Saved" not in " ".join(await client.say("/menu"))
    assert "Saved" in " ".join(await client.press("meal:done"))
    declined = " ".join(await client.say("Not now"))
    assert "free plan" in declined and "Estimate" not in declined


def test_english_catalog_and_prompt_have_no_russian():
    assert not [k for k, v in i18n.EN.items() if CYRILLIC.search(v)]
    assert not CYRILLIC.search(load_system_prompt("en"))
