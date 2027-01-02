"""Диалоговые тесты бота (aiogram 3.31): онбординг, фото, лимит, меню.

MockedBot убрали из aiogram 3.31, поэтому тесты идут через StubBot:
подкласс Bot с перекрытым __call__, который фиксирует исходящие
методы и возвращает объекты-заглушки. Запуск: pytest в CI.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import UTC, datetime

import pytest
from aiogram import Bot
from aiogram.methods.base import TelegramMethod
from aiogram.types import CallbackQuery, Chat, Message, Update, User
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from calsnap.bot.config import Settings
from calsnap.bot_main import build_dispatcher
from calsnap.core.digest import parse_digest
from calsnap.db.models import Base
from calsnap.db.repository import Repository

USER_ID = 42


class StubBot(Bot):
    """Bot, который не обращается к сети: фиксирует вызовы методов."""

    def __init__(self) -> None:
        super().__init__(token="123456:AAHfakeTokenForTests")
        self.calls: list[TelegramMethod] = []

    async def __call__(self, method: TelegramMethod, timeout=None,
                       **kwargs):
        self.calls.append(method)
        method_name = type(method).__name__
        if method_name == "SendInvoice":
            return None
        if method_name == "AnswerPreCheckoutQuery":
            return True
        chat_id = getattr(method, "chat_id", USER_ID)
        return Message.model_construct(
            message_id=1,
            date=datetime.now(UTC),
            chat=Chat(id=chat_id, type="private"),
            from_user=User(id=USER_ID, is_bot=True, first_name="bot"),
            text=getattr(method, "text", None),
        )

    async def send_chat_action(self, chat_id, action, **kwargs):
        self.calls.append(type("SendChatActionStub", (), {})())
        return True

    async def get_file(self, file_id, **kwargs):
        from aiogram.types import File

        return File.model_construct(file_id=file_id,
                                    file_unique_id="u",
                                    file_path="photos/x.jpg")

    async def download_file(self, file_path, destination=None, **kwargs):
        return None

    def last_texts(self) -> list[str]:
        texts = []
        for call in self.calls:
            text = getattr(call, "text", None)
            if text:
                texts.append(text)
        return texts


class FakeQueue:
    def __init__(self) -> None:
        self.jobs: list[dict] = []

    async def enqueue_job(self, name: str, **kwargs) -> None:
        self.jobs.append({"name": name, **kwargs})


def make_message(uid: int = USER_ID, text: str | None = None,
                 photo=None, voice=None) -> Message:
    return Message.model_construct(
        message_id=1, date=datetime.now(UTC),
        chat=Chat(id=uid, type="private"),
        from_user=User(id=uid, is_bot=False, first_name="Test"),
        text=text, photo=photo, voice=voice,
    )


def photo_sizes():
    from aiogram.types import PhotoSize

    return [
        PhotoSize.model_construct(file_id="small", file_unique_id="u1",
                                  width=90, height=90),
        PhotoSize.model_construct(file_id="large", file_unique_id="u2",
                                  width=1280, height=960),
    ]


@pytest.fixture()
async def stack():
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

    settings = Settings(bot_token="123456:AAHfake", openrouter_api_key="k",
                        database_url="sqlite+aiosqlite:///:memory:",
                        redis_url="redis://localhost:6379/0")
    queue = FakeQueue()
    # Настоящая сборка из bot_main: своя сборка в тесте скрывала, что
    # /start и /weight не подключены к запускаемому боту.
    dp = build_dispatcher(settings, repo_factory, queue)
    yield dp, queue, repo_factory
    await engine.dispose()


@pytest.mark.asyncio
async def test_start_sends_onboarding(stack):
    """Первый шаг онбординга: вопрос про цель (не про еду)."""
    dp, _, _ = stack
    bot = StubBot()
    await dp.feed_update(bot, Update(update_id=1,
                                     message=make_message(text="/start")))
    texts = bot.last_texts()
    assert any("Какая у тебя цель" in text for text in texts)


@pytest.mark.asyncio
async def test_weight_command_is_handled(stack):
    dp, _, _ = stack
    bot = StubBot()
    await dp.feed_update(bot, Update(update_id=1,
                                     message=make_message(text="/weight")))
    assert any("/weight 82.5" in text for text in bot.last_texts())


@pytest.mark.asyncio
async def test_photo_enqueues_job(stack):
    dp, queue, _ = stack
    bot = StubBot()
    await dp.feed_update(bot, Update(update_id=1,
                                     message=make_message(text="/start")))
    await dp.feed_update(bot, Update(update_id=2, message=make_message(
        photo=photo_sizes())))
    assert len(queue.jobs) == 1
    assert queue.jobs[0]["name"] == "analyze_photo"
    assert queue.jobs[0]["file_id"] == "large"


@pytest.mark.asyncio
async def test_limit_shows_paywall(stack):
    dp, _, repo_factory = stack
    digest = parse_digest({
        "dish": "Плов", "total_grams": 320, "confidence": 0.7,
        "items": [{"name": "рис", "grams": 180, "confidence": 0.8}],
        "range_pct": 15,
    })
    async with repo_factory() as repo:
        for _ in range(5):
            await repo.save_meal_from_digest(USER_ID, digest, "test:free")
        await repo.session.commit()
    bot = StubBot()
    await dp.feed_update(bot, Update(update_id=3, message=make_message(
        photo=photo_sizes())))
    texts = " ".join(bot.last_texts())
    assert "лимит" in texts.lower()
    assert "199" in texts


@pytest.mark.asyncio
async def test_today_command_renders_summary(stack):
    dp, _, repo_factory = stack
    digest = parse_digest({
        "dish": "Омлет", "total_grams": 200, "confidence": 0.8,
        "items": [{"name": "омлет", "grams": 200, "confidence": 0.8}],
        "range_pct": 10,
    })
    async with repo_factory() as repo:
        await repo.save_meal_from_digest(USER_ID, digest, "test:free")
        await repo.session.commit()
    bot = StubBot()
    await dp.feed_update(bot, Update(update_id=4,
                                     message=make_message(text="Сегодня")))
    assert any("Съедено" in text for text in bot.last_texts())


@pytest.mark.asyncio
async def test_meal_half_scales(stack):
    dp, _, repo_factory = stack
    digest = parse_digest({
        "dish": "Плов", "total_grams": 320, "confidence": 0.7,
        "items": [{"name": "рис", "grams": 180, "confidence": 0.8}],
        "range_pct": 15,
    })
    async with repo_factory() as repo:
        await repo.save_meal_from_digest(USER_ID, digest, "test:free")
        await repo.session.commit()
        before = (await repo.today_payload(USER_ID, "ru"))["eaten"]
    bot = StubBot()
    await dp.feed_update(bot, Update(update_id=5, callback_query=CallbackQuery.model_construct(
        id="1", from_user=User(id=USER_ID, is_bot=False, first_name="T"),
        chat_instance="1", data="meal:half",
        message=make_message(text="card"))))
    async with repo_factory() as repo:
        after = (await repo.today_payload(USER_ID, "ru"))["eaten"]
    assert after < before


@pytest.mark.asyncio
async def test_voice_enqueues_job(stack):
    dp, queue, _ = stack
    bot = StubBot()
    from aiogram.types import Voice

    await dp.feed_update(bot, Update(update_id=6, message=make_message(
        voice=Voice.model_construct(file_id="voice1", file_unique_id="v1",
                                    duration=12))))
    assert len(queue.jobs) == 1
    assert queue.jobs[0]["name"] == "analyze_voice"


@pytest.mark.asyncio
async def test_export_sends_csv_document(stack):
    """/export: документ с выгрузкой и подпись с цифрами (152-ФЗ ст. 20)."""
    dp, _, repo_factory = stack
    digest = parse_digest({
        "dish": "Плов", "total_grams": 320, "confidence": 0.7,
        "items": [{"name": "рис", "grams": 180, "confidence": 0.8}],
        "range_pct": 15,
    })
    async with repo_factory() as repo:
        await repo.save_meal_from_digest(USER_ID, digest, "test:free")
        await repo.add_weight(USER_ID, 82.4)
        await repo.session.commit()
    bot = StubBot()
    await dp.feed_update(bot, Update(update_id=7,
                                     message=make_message(text="/export")))
    sent = [c for c in bot.calls if type(c).__name__ == "SendDocument"]
    assert len(sent) == 1
    caption = sent[0].caption or ""
    assert "1 приёмов" in caption          # цифры берутся из выгрузки
    assert "1 взвешиваний" in caption
    assert "/delete_me" in caption
    payload = _document_payload(sent[0])
    text = payload.decode("utf-8")
    assert text.startswith("\ufeff")            # BOM: Excel + кириллица
    assert "day,time,eaten_at_utc" in text
    assert "рис" in text


@pytest.mark.asyncio
async def test_repeat_offers_history_and_records(stack):
    """/repeat: кнопки истории, выбор переносит приём в сегодня.

    Повтор - сценарий без LLM и без фото: проверяем, что диалог
    показывает историю кнопками и запись увеличивает дневной итог.
    """
    dp, _, repo_factory = stack
    digest = parse_digest({
        "dish": "Плов", "total_grams": 320, "confidence": 0.7,
        "items": [{"name": "рис", "grams": 180, "confidence": 0.8}],
        "range_pct": 15,
    })
    async with repo_factory() as repo:
        meal_id = await repo.save_meal_from_digest(USER_ID, digest, "test:free")
        await repo.session.commit()
        before = (await repo.today_payload(USER_ID, "ru"))["eaten"]
    bot = StubBot()
    await dp.feed_update(bot, Update(update_id=8,
                                     message=make_message(text="Повтор")))
    offered = [c for c in bot.calls
               if type(c).__name__ == "SendMessage"
               and getattr(c.reply_markup, "inline_keyboard", None)]
    assert offered, "история должна прийти кнопками"
    buttons = [b for row in offered[-1].reply_markup.inline_keyboard
               for b in row]
    assert buttons[0].callback_data == f"repeat:{meal_id}"
    assert "ккал" in buttons[0].text

    await dp.feed_update(bot, Update(update_id=9, callback_query=(
        CallbackQuery.model_construct(
            id="1", from_user=User(id=USER_ID, is_bot=False,
                                   first_name="T"),
            chat_instance="1", data=f"repeat:{meal_id}",
            message=make_message(text="card")))))
    async with repo_factory() as repo:
        after = (await repo.today_payload(USER_ID, "ru"))["eaten"]
    assert after > before
    assert any("Съедено" in text for text in bot.last_texts())


@pytest.mark.asyncio
async def test_repeat_empty_history_hint(stack):
    dp, _, _ = stack
    bot = StubBot()
    await dp.feed_update(bot, Update(update_id=10,
                                     message=make_message(text="/repeat")))
    assert any("нечего повторять" in text for text in bot.last_texts())


@pytest.mark.asyncio
async def test_week_command_shows_full_report(stack):
    """/week: сводный недельный отчёт диетолога (не только средние)."""
    dp, _, repo_factory = stack
    digest = parse_digest({
        "dish": "Плов", "total_grams": 320, "confidence": 0.7,
        "items": [{"name": "рис", "grams": 180, "confidence": 0.8}],
        "range_pct": 15,
    })
    async with repo_factory() as repo:
        await repo.save_meal_from_digest(USER_ID, digest, "test:week")
        await repo.session.commit()
    bot = StubBot()
    await dp.feed_update(bot, Update(update_id=11,
                                      message=make_message(text="/week")))
    report = " ".join(bot.last_texts())
    assert "1/7" in report            # один день с записями из семи
    assert "Белок" in report
    assert "серия" in report.lower()  # лучшая серия дней
    assert "- " in report             # задачи на неделю


def _document_payload(method) -> bytes:
    """Байты файла из SendDocument: BufferedInputFile лежит в document."""
    document = method.document
    data = getattr(document, "data", None)
    if isinstance(data, (bytes, bytearray)):
        return bytes(data)
    # aiogram оборачивает входной файл: content виден через .file или docs
    inner = getattr(document, "file", None)
    if inner is not None:
        data = getattr(inner, "data", None)
        if isinstance(data, (bytes, bytearray)):
            return bytes(data)
    raise AssertionError(f"no payload in {type(document).__name__}")


def _barcode_stubs(monkeypatch, found: bool) -> None:
    """Снимок "читается" как штрихкод; база отвечает без сети."""
    from calsnap.bot import handlers
    from calsnap.core.barcode import BarcodeLookup

    payload = {"product": {"product_name": "Молоко", "brands": "Тест",
                           "nutriments": {"energy-kcal_100g": 60}}}
    monkeypatch.setattr(handlers, "decode_barcode",
                        lambda data: "4600682000426")
    monkeypatch.setattr(handlers, "BarcodeLookup", lambda: BarcodeLookup(
        http_get=lambda url, headers: payload if found else {"product": {}}))


@pytest.mark.asyncio
async def test_barcode_photo_shows_product(stack, monkeypatch):
    dp, queue, _ = stack
    _barcode_stubs(monkeypatch, found=True)
    bot = StubBot()
    await dp.feed_update(bot, Update(update_id=10, message=make_message(
        photo=photo_sizes())))
    assert queue.jobs == []
    offered = [c for c in bot.calls
               if type(c).__name__ == "SendMessage"
               and getattr(c.reply_markup, "inline_keyboard", None)]
    assert "Молоко" in offered[-1].text
    button = offered[-1].reply_markup.inline_keyboard[0][0]
    assert button.callback_data == "bc:4600682000426:100"


@pytest.mark.asyncio
async def test_unknown_barcode_photo_goes_to_model(stack, monkeypatch):
    dp, queue, _ = stack
    _barcode_stubs(monkeypatch, found=False)
    bot = StubBot()
    await dp.feed_update(bot, Update(update_id=11, message=make_message(
        photo=photo_sizes())))
    assert queue.jobs[0]["name"] == "analyze_photo"
    assert queue.jobs[0]["barcode"] == "4600682000426"


@pytest.mark.asyncio
async def test_unknown_barcode_without_food_says_not_found(monkeypatch):
    import io

    from PIL import Image

    from calsnap import worker
    from calsnap.bot import i18n
    from calsnap.core.digest import DigestError

    class PhotoBot(StubBot):
        async def download_file(self, file_path, destination=None, **kwargs):
            buffer = io.BytesIO()
            Image.new("RGB", (64, 64)).save(buffer, format="JPEG")
            destination.write(buffer.getvalue())

    async def not_food(**kwargs):
        raise DigestError("not_food", "no food")

    monkeypatch.setattr(worker, "_analyze_with_fallback", not_food)
    bot = PhotoBot()
    ctx = {"bot": bot, "settings": None, "http_client": None}
    await worker.analyze_photo(ctx, user_id=USER_ID, chat_id=USER_ID,
                               message_id=1, file_id="large", lang="ru",
                               barcode="4600682000426")
    assert i18n.t("ru", "barcode_not_found") in bot.last_texts()
