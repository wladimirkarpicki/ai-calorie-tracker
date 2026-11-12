"""ctx-контракт worker-а: startup кладёт в ctx всё, что читают задания.

Ловит баг: startup клал в ctx только settings/engine/factory/
reconcile_task, а задания читают ctx["bot"], ctx["http_client"] и
ctx["repo_factory"] (worker.py, reminders_job.py). Из-за этого
analyze_photo/analyze_voice падали с KeyError на первой строке:
прогресс-сообщение не редактировалось, приём не писался, а cron
reminders_job ломался раз в 15 минут.

Тесты идут через настоящий worker_main.startup (env -> настройки ->
Bot -> engine): подменяются только транспорт бота (иначе сеть) и
vision/ASR-провайдеры. Фоновая сверка платежей заглушена: у неё свои
тесты (test_reconcile.py), а здесь она только гоняла бы БД.
"""

from __future__ import annotations

import ast
import asyncio
import contextlib
import io
from datetime import UTC, datetime
from pathlib import Path

import pytest
from aiogram.types import Chat, File, Message, User
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from calsnap.core.digest import parse_digest
from calsnap.db.models import Base, Meal
from calsnap.db.repository import Repository

USER_ID = 4242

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


def _test_image() -> bytes:
    """Настоящий маленький JPEG: worker сжимает его через PIL."""
    from PIL import Image

    img = Image.new("RGB", (900, 700), (240, 235, 230))
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=88)
    return buffer.getvalue()


TEST_IMAGE = _test_image()


class StubSession:
    """Транспортная сессия бота без сети."""

    def __init__(self) -> None:
        self.closed = False

    async def close(self) -> None:
        self.closed = True


class StubBot:
    """Бот без сети: перехватывает get_file/download/edit/send."""

    def __init__(self, token: str, **kwargs) -> None:
        self.token = token
        self.session = StubSession()
        self.edited: list[str] = []
        self.sent: list[str] = []

    async def get_file(self, file_id, **kwargs):
        return File.model_construct(file_id=file_id, file_unique_id="u",
                                    file_path="photos/x.jpg")

    async def download_file(self, path, destination=None, **kwargs):
        if destination is None:
            destination = io.BytesIO()
        destination.write(TEST_IMAGE)
        return destination

    async def edit_message_text(self, chat_id=None, message_id=None,
                                text=None, **kwargs):
        self.edited.append(text or "")
        return Message.model_construct(
            message_id=message_id or 1, date=datetime.now(UTC),
            chat=Chat(id=chat_id or USER_ID, type="private"),
            from_user=User(id=999, is_bot=True, first_name="bot"),
            text=text)

    async def send_message(self, chat_id, text=None, **kwargs):
        self.sent.append(text or "")
        return Message.model_construct(
            message_id=1, date=datetime.now(UTC),
            chat=Chat(id=chat_id, type="private"),
            from_user=User(id=999, is_bot=True, first_name="bot"),
            text=text)


async def _idle_reconcile_loop(factory) -> None:
    """Заглушка фоновой сверки: реальная живёт в test_reconcile.py.

    Здесь она только мешала бы: дёргала бы БД, пока задание работает
    с тем же in-memory соединением.
    """
    await asyncio.sleep(3600)


def _setup_env(monkeypatch) -> None:
    monkeypatch.setenv("BOT_TOKEN", "123456:AA-test-bot-token")
    monkeypatch.setenv("USER_BOT_TOKEN", "654321:AA-test-user-bot-token")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-openrouter-key")
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///:memory:")


async def _create_tables(ctx) -> None:
    async with ctx["engine"].begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def _run_startup(monkeypatch, stub_bot: bool,
                       unset_user_token: bool = False) -> dict:
    """Настоящий startup worker_main с тестовыми настройками."""
    from calsnap import worker_main

    _setup_env(monkeypatch)
    if unset_user_token:
        monkeypatch.delenv("USER_BOT_TOKEN", raising=False)
    monkeypatch.setattr("calsnap.worker_main.reconcile_loop",
                        _idle_reconcile_loop)
    if stub_bot:
        monkeypatch.setattr("aiogram.Bot", StubBot)
    ctx: dict = {}
    await worker_main.startup(ctx)
    try:
        await _create_tables(ctx)
    except Exception:
        await worker_main.shutdown(ctx)
        raise
    return ctx


@pytest.fixture
async def started_ctx(monkeypatch):
    """startup с настоящим Bot (сеть не трогается): контракт ctx."""
    ctx = await _run_startup(monkeypatch, stub_bot=False)
    try:
        yield ctx
    finally:
        from calsnap import worker_main

        await worker_main.shutdown(ctx)


@pytest.fixture
async def stub_bot_ctx(monkeypatch):
    """Тот же startup, но транспорт бота - заглушка: задания без сети."""
    ctx = await _run_startup(monkeypatch, stub_bot=True)
    try:
        yield ctx, ctx["bot"]
    finally:
        from calsnap import worker_main

        await worker_main.shutdown(ctx)


def _job_ctx_keys() -> dict[str, set[str]]:
    """Ключи ctx[...], которые читают задания worker-а, по имени задания.

    Парсим настоящие исходники (как test_worker_registration.py): новый
    ключ в задании автоматически становится частью контракта.
    """
    src = Path(__file__).resolve().parents[2] / "src" / "calsnap"
    jobs = {
        "analyze_photo": ("worker.py", "analyze_photo"),
        "analyze_voice": ("worker.py", "analyze_voice"),
        "reminders_job": ("reminders_job.py", "reminders_job"),
        "reconcile_job": ("worker_main.py", "reconcile_job"),
    }
    result: dict[str, set[str]] = {}
    for job, (filename, func_name) in jobs.items():
        tree = ast.parse((src / filename).read_text(encoding="utf-8"))
        keys: set[str] = set()
        for node in ast.walk(tree):
            if not (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and node.name == func_name):
                continue
            for sub in ast.walk(node):
                if (isinstance(sub, ast.Subscript)
                        and isinstance(sub.value, ast.Name)
                        and sub.value.id == "ctx"
                        and isinstance(sub.slice, ast.Constant)
                        and isinstance(sub.slice.value, str)):
                    keys.add(sub.slice.value)
        assert keys, f"в задании {job} не нашли ни одного ctx[...]"
        result[job] = keys
    return result


async def test_startup_puts_every_ctx_key_jobs_read(started_ctx):
    """Каждый ключ, который читает задание, лежит в ctx после startup."""
    ctx = started_ctx
    for job, keys in _job_ctx_keys().items():
        for key in sorted(keys):
            assert key in ctx, (
                f"{job} читает ctx[{key!r}], а startup его не кладёт")


async def test_startup_creates_bot_http_client_repo_factory(started_ctx):
    """Три ключа из бага: bot, http_client, repo_factory."""
    from aiogram import Bot

    ctx = started_ctx
    assert isinstance(ctx["bot"], Bot), "ctx['bot'] не создан"
    # Аварийный контур vision (analyze_image) ждёт синхронный HttpClient:
    # post(url, ...) -> объект с .status и .json().
    assert callable(getattr(ctx["http_client"], "post", None)), (
        "ctx['http_client'] не умеет post()")
    async with ctx["repo_factory"]() as repo:
        assert isinstance(repo, Repository), (
            "repo_factory должен отдавать Repository")


async def test_startup_bot_uses_user_bot_token(started_ctx):
    """Бот заданий - пользовательский: карточки и напоминания ему."""
    assert started_ctx["bot"].token == "654321:AA-test-user-bot-token"


async def test_bot_token_falls_back_to_bot_token(monkeypatch):
    """Дев-стенд: USER_BOT_TOKEN не задан, работает BOT_TOKEN."""
    ctx = await _run_startup(monkeypatch, stub_bot=False,
                             unset_user_token=True)
    try:
        assert ctx["bot"].token == "123456:AA-test-bot-token"
    finally:
        from calsnap import worker_main

        await worker_main.shutdown(ctx)


async def test_startup_starts_reconcile_task(monkeypatch):
    """Фоновая сверка по-прежнему поднимается настоящим циклом."""
    from calsnap import worker_main
    from calsnap.db.repository import Repository as Repo

    _setup_env(monkeypatch)

    async def _noop_reconcile_once(factory):
        return {}

    async def _noop_purge(self):
        return 0

    monkeypatch.setattr("calsnap.payments.reconcile.reconcile_once",
                        _noop_reconcile_once)
    monkeypatch.setattr(Repo, "purge_expired_photos", _noop_purge)
    ctx: dict = {}
    await worker_main.startup(ctx)
    try:
        task = ctx["reconcile_task"]
        assert isinstance(task, asyncio.Task)
        assert not task.done(), "цикл сверки умер на старте"
    finally:
        await worker_main.shutdown(ctx)


async def test_shutdown_releases_bot_and_engine(monkeypatch):
    """shutdown останавливает сверку, закрывает сессию бота и движок."""
    from calsnap import worker_main

    _setup_env(monkeypatch)
    monkeypatch.setattr("calsnap.worker_main.reconcile_loop",
                        _idle_reconcile_loop)
    monkeypatch.setattr("aiogram.Bot", StubBot)
    disposed: list[str] = []
    orig_dispose = AsyncEngine.dispose

    async def spy_dispose(self, *args, **kwargs):
        disposed.append("engine")
        return await orig_dispose(self, *args, **kwargs)

    monkeypatch.setattr(AsyncEngine, "dispose", spy_dispose)
    ctx: dict = {}
    await worker_main.startup(ctx)
    bot, task = ctx["bot"], ctx["reconcile_task"]
    await worker_main.shutdown(ctx)
    with contextlib.suppress(asyncio.CancelledError):
        await task
    assert task.cancelled(), "фоновая сверка платежей не остановлена"
    assert bot.session.closed, "сессия бота не закрыта"
    assert disposed, "движок БД не освобождён"
    await worker_main.shutdown(ctx)   # повторный вызов безопасен


async def test_analyze_photo_full_path(stub_bot_ctx, monkeypatch):
    """Реальный startup -> analyze_photo: карточка отправлена, приём записан."""
    ctx, bot = stub_bot_ctx
    import calsnap.worker as worker

    async def fake_analyze(image_bytes, system_prompt, settings,
                           http_client):
        from calsnap.vision.chain import VisionResult

        return VisionResult(digest=parse_digest(STUB_DIGEST),
                            model="stub:vision")

    monkeypatch.setattr(worker, "_analyze_with_fallback", fake_analyze)
    result = await worker.analyze_photo(
        ctx, user_id=USER_ID, chat_id=USER_ID, message_id=42,
        file_id="photo-file", lang="ru")
    assert result["status"] == "ok"
    assert any("Плов с курицей" in text for text in bot.edited), (
        "карточка блюда не отправлена")
    assert any("ккал" in text for text in bot.edited)
    async with ctx["factory"]() as session:
        meals = (await session.execute(
            select(Meal).where(Meal.user_id == USER_ID))).scalars().all()
    assert len(meals) == 1, "приём по фото не записан"
    assert meals[0].model == "stub:vision"


async def test_analyze_voice_full_path(stub_bot_ctx, monkeypatch):
    """Реальный startup -> analyze_voice: ASR подменён, приём записан."""
    ctx, bot = stub_bot_ctx
    import calsnap.speech.transcribe as tr
    import calsnap.vision.text as vt
    import calsnap.worker as worker

    def fake_transcribe(self, ogg_bytes, language="ru"):
        return tr.Transcription(text="плов 300 г", engine="stub",
                                language="ru", duration_sec=12.0)

    async def fake_parse(text, lang, **kwargs):
        return parse_digest(STUB_DIGEST)

    monkeypatch.setattr(tr.RouterTranscriber, "transcribe", fake_transcribe)
    monkeypatch.setattr(vt, "parse_text_meal", fake_parse)
    result = await worker.analyze_voice(
        ctx, user_id=USER_ID, chat_id=USER_ID, message_id=42,
        file_id="voice-file", lang="ru")
    assert result["status"] == "ok"
    assert result["transcript"] == "плов 300 г"
    assert any("Плов с курицей" in text for text in bot.edited), (
        "карточка блюда не отправлена")
    async with ctx["factory"]() as session:
        meals = (await session.execute(
            select(Meal).where(Meal.user_id == USER_ID))).scalars().all()
    assert len(meals) == 1, "голосовой приём не записан"


async def test_reminders_job_full_path(stub_bot_ctx):
    """Реальный startup -> reminders_job: напоминание ушло и записано."""
    from calsnap.reminders_job import reminders_job

    ctx, bot = stub_bot_ctx
    now = datetime.now()
    async with ctx["repo_factory"]() as repo:
        user = await repo.get_or_create_user(USER_ID)
        user.reminders_enabled = True
        user.reminder_time = f"{now.hour:02d}:{now.minute:02d}"
        user.norm_kcal = 2000
    stats = await reminders_job(ctx)
    assert stats["sent"] == 1, "напоминание не ушло"
    assert stats["checked"] == 1
    assert any("2000" in text for text in bot.sent), bot.sent
    async with ctx["repo_factory"]() as repo:
        user = await repo.get_or_create_user(USER_ID)
        assert user.reminder_sent_at is not None, (
            "факт отправки не сохранён")
