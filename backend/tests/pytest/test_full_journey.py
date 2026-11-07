"""Сквозной диалоговый тест: онбординг -> фото -> карточка -> дневник.

Ловит интеграционные баги между worker, репозиторием и форматированием,
которые юнит-тесты не видят. Vision-провайдер подменён, бот и очередь
работают по-настоящему.
"""

from __future__ import annotations

from datetime import UTC, datetime
from io import BytesIO

import pytest
from aiogram import Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods.base import TelegramMethod
from aiogram.types import (
    Chat,
    File,
    Message,
    PhotoSize,
    Update,
    User,
)
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.core.digest import parse_digest
from calsnap.db.models import Base
from calsnap.db.repository import Repository

USER_ID = 999


def _test_image() -> bytes:
    """Настоящий маленький JPEG: worker сжимает его через PIL."""
    from io import BytesIO

    from PIL import Image

    img = Image.new("RGB", (900, 700), (240, 235, 230))
    b = BytesIO()
    img.save(b, format="JPEG", quality=88)
    return b.getvalue()


TEST_IMAGE = _test_image()

STUB_DIGEST = {
    "dish": "Плов с курицей",
    "total_grams": 320,
    "confidence": 0.72,
    "items": [
        {"name": "рис отварной", "grams": 180, "confidence": 0.8},
        {"name": "курица", "grams": 90, "confidence": 0.7},
        {"name": "масло растительное", "grams": 20, "hidden": True,
         "confidence": 0.4},
    ],
    "alcohol_grams": 0,
    "range_pct": 15,
}


class StubBot:
    def __init__(self) -> None:
        self.calls: list[TelegramMethod] = []
        self.id = 999

    @property
    def bot(self):
        return self

    async def __call__(self, method: TelegramMethod, timeout=None):
        self.calls.append(method)
        name = type(method).__name__
        if name == "SendInvoice":
            return None
        if name == "AnswerPreCheckoutQuery":
            return True
        chat_id = getattr(method, "chat_id", USER_ID)
        return Message.model_construct(
            message_id=1, date=datetime.now(UTC),
            chat=Chat(id=chat_id, type="private"),
            from_user=User(id=999, is_bot=True, first_name="bot"),
            text=getattr(method, "text", None))

    async def get_file(self, file_id, **kwargs):
        return File.model_construct(file_id=file_id, file_unique_id="u",
                                    file_path="photos/x.jpg")

    async def send_chat_action(self, chat_id, action, **kwargs):
        return True

    async def edit_message_text(self, chat_id=None, message_id=None,
                                 text=None, **kwargs):
        self.calls.append(type("M", (), {"text": text})())
        return Message.model_construct(
            message_id=message_id or 1, date=datetime.now(UTC),
            chat=Chat(id=chat_id or USER_ID, type="private"),
            from_user=User(id=999, is_bot=True, first_name="bot"), text=text)

    async def download_file(self, path, destination=None, **kwargs):
        if destination is None:
            return BytesIO(TEST_IMAGE)
        destination.write(TEST_IMAGE)
        return destination

    def texts(self) -> list[str]:
        return [getattr(c, "text", "") for c in self.calls
                if getattr(c, "text", "")]


class RunQueue:
    """Очередь, которая выполняет реальный worker с подменным vision."""

    def __init__(self, bot, repo_factory) -> None:
        self.bot = bot
        self.repo_factory = repo_factory

    async def enqueue_job(self, name: str, **kwargs) -> None:
        import calsnap.worker as worker

        async def fake_analyze(image_bytes, system_prompt, settings,
                               http_client):
            from calsnap.vision.chain import VisionResult

            return VisionResult(digest=parse_digest(STUB_DIGEST),
                                 model="stub:vision")

        orig = worker._analyze_with_fallback
        # если тест уже подменил провайдера (fake_*), не переопределяем
        already = getattr(orig, "__name__", "").startswith("fake_")
        if not already:
            worker._analyze_with_fallback = fake_analyze
        try:
            if name == "analyze_photo":
                settings = _StubSettings()
                ctx = {"bot": self.bot, "settings": settings,
                       "repo_factory": self.repo_factory,
                       "http_client": None}
                await worker.analyze_photo(ctx, **kwargs)
            elif name == "analyze_voice":
                settings = _StubSettings()
                ctx = {"bot": self.bot, "settings": settings,
                       "repo_factory": self.repo_factory,
                       "http_client": None}
                await worker.analyze_voice(ctx, **kwargs)
        finally:
            if not already:
                worker._analyze_with_fallback = orig


class _StubSettings:
    google_ai_studio_key = "k"
    vision_provider = "google"
    google_vision_model = "m"
    openrouter_api_key = "k"
    vision_chain = ("m",)


def make_message(text=None, photo=None, uid=USER_ID, lang="ru",
                 voice=None) -> Message:
    return Message.model_construct(
        message_id=1, date=datetime.now(UTC),
        chat=Chat(id=uid, type="private"),
        from_user=User(id=uid, is_bot=False, first_name="T",
                      language_code=lang),
        text=text, photo=photo, voice=voice)


def photo_sizes():
    return [PhotoSize.model_construct(file_id="small", file_unique_id="1",
                                      width=90, height=90),
            PhotoSize.model_construct(file_id="large", file_unique_id="2",
                                      width=1280, height=960)]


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

    from calsnap.bot.config import Settings
    from calsnap.bot.handlers import build_router
    from calsnap.bot.meal_handlers import build_meal_router
    from calsnap.bot.onboarding import build_onboarding_router

    settings = Settings(bot_token="1:x", openrouter_api_key="k",
                        database_url="sqlite+aiosqlite:///:memory:",
                        redis_url="redis://localhost:6379/0")
    bot = StubBot()
    queue = RunQueue(bot, repo_factory)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(build_onboarding_router(settings, repo_factory))
    dp.include_router(build_router(settings, queue, repo_factory))
    dp.include_router(build_meal_router(settings, repo_factory, None))
    yield dp, repo_factory, bot, queue
    await engine.dispose()


@pytest.mark.asyncio
async def test_full_journey_photo(stack):
    """Онбординг -> фото -> карточка с ккал -> запись в дневник."""
    dp, repo_factory, bot, queue = stack

    # 1. онбординг полностью
    for i, step in enumerate(["/start", "Снизить вес", "Мужской",
                              "30 180 80", "Сидячий", "Согласен"]):
        await dp.feed_update(bot, Update(update_id=i + 1,
                                         message=make_message(step)))
    async with repo_factory() as repo:
        user = await repo.get_or_create_user(USER_ID)
        assert user.norm_kcal == 1816
        assert user.consent_pd_at is not None

    # 2. фото -> реальный worker с подменным vision
    await dp.feed_update(bot, Update(update_id=20,
                                     message=make_message(
                                         photo=photo_sizes())))

    # 3. проверяем карточку блюда
    card = [t for t in bot.texts() if "Плов с курицей" in t]
    assert card, "карточка блюда не отправлена"
    assert "ккал" in card[0]

    # 4. приём записан в дневник
    async with repo_factory() as repo:
        user = await repo.get_or_create_user(USER_ID)
        meals = await repo._day_meals(user, _today())
        assert len(meals) == 1
        assert meals[0].source == "photo"
        assert meals[0].kcal_min > 0
        today = await repo.today_payload(USER_ID, "ru")
        assert today["eaten"] > 0
        assert today["quota"]["used"] == 1


@pytest.mark.asyncio
async def test_photo_not_food_message(stack):
    """Модель ответила 'не похоже на еду' - понятное сообщение."""
    dp, repo_factory, bot, queue = stack
    import calsnap.worker as worker
    from calsnap.core.digest import DigestError

    async def fake_not_food(image_bytes, system_prompt, settings,
                            http_client):
        raise DigestError("not_food", "no food")

    orig = worker._analyze_with_fallback
    worker._analyze_with_fallback = fake_not_food
    try:
        await dp.feed_update(bot, Update(update_id=21,
                                         message=make_message(
                                             photo=photo_sizes())))
    finally:
        worker._analyze_with_fallback = orig

    assert any("Не похоже на еду" in t for t in bot.texts())


@pytest.mark.asyncio
async def test_voice_journey(stack):
    """Голос -> ASR (подменён) -> дигест -> дневник."""
    dp, repo_factory, bot, queue = stack
    import calsnap.speech.transcribe as tr
    import calsnap.vision.text as vt

    def fake_transcribe(self, *args, **kwargs):
        return tr.Transcription(text="плов 300 г", engine="gigaam",
                                language="ru", duration_sec=12.0)

    async def fake_parse(text, lang, chain, client, api_key):
        return parse_digest(STUB_DIGEST)

    orig_t = tr.RouterTranscriber.transcribe
    orig_p = vt.parse_text_meal
    tr.RouterTranscriber.transcribe = fake_transcribe
    vt.parse_text_meal = fake_parse
    try:
        from aiogram.types import Voice

        await dp.feed_update(bot, Update(update_id=22, message=make_message(
            voice=Voice.model_construct(file_id="v1", file_unique_id="1",
                                        duration=12))))
    finally:
        tr.RouterTranscriber.transcribe = orig_t
        vt.parse_text_meal = orig_p

    async with repo_factory() as repo:
        user = await repo.get_or_create_user(USER_ID)
        meals = await repo._day_meals(user, _today())
        assert len(meals) == 1, "голосовой приём не записан"


def _today():
    from datetime import date
    return date.today()
