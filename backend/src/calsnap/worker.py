"""ARQ worker: задача анализа фото.

Скачивает фото через bot API, сжимает до 1280px (дешевле тарификация),
вызывает цепочку vision (docs/15), валидирует дигест (core.digest),
сохраняет приём и редактирует прогресс-сообщение карточкой блюда.
"""

from __future__ import annotations

import asyncio
import io
import logging
import os

from aiogram import Bot

from calsnap.core.digest import DigestError
from calsnap.vision.chain import VisionUnavailableError
from calsnap.vision.prompt import load_system_prompt

logger = logging.getLogger(__name__)

# Сколько держи ссылку на фото после распознавания.
# 0 = удалять сразу после анализа (предпочтение заказчика, docs/13).
PHOTO_TTL_HOURS = int(os.getenv("PHOTO_TTL_HOURS", "0"))
MAX_EDGE_PX = 1280
JPEG_QUALITY = 82


def compress_jpeg(image_bytes: bytes, max_edge: int = MAX_EDGE_PX,
                  quality: int = JPEG_QUALITY) -> bytes:
    """Уменьшение фото до max_edge по длинной стороне (JPEG)."""
    from PIL import Image

    with Image.open(io.BytesIO(image_bytes)) as img:
        img = img.convert("RGB")
        width, height = img.size
        scale = min(1.0, max_edge / max(width, height))
        if scale < 1.0:
            img = img.resize((int(width * scale), int(height * scale)),
                             Image.LANCZOS)
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=quality, optimize=True)
        return buffer.getvalue()


def lang_text(lang: str, key: str) -> str:
    from calsnap.bot import i18n
    return i18n.t(lang, key)


async def _analyze_with_fallback(image_bytes: bytes, system_prompt: str,
                                 settings, http_client):
    """Цепочка vision-провайдеров с автоматическим переключением.

    Порядок (проверено на реальном API 06-07.11.2026):

    1. Google AI Studio free tier: gemini-3.5-flash-lite -> 3.8-flash ->
       flash-lite-latest. Боевой провайдер, но с 07.11.2026 отдаёт
       geo-блок "User location is not supported" - тогда цепочка идёт
       дальше автоматически.
    2. NVIDIA NIM: llama-3.2-90b-vision даёт валидный дигест (58,9 с),
       но terms запрещают продакшен, поэтому резерв только для
       тестового стенда.
    3. OpenRouter цепочка: аварийный контур.

    Провайдер переключается флагом VISION_PROVIDER: google (дефолт),
    nvidia, openrouter.
    """
    from calsnap.core.digest import DigestError
    from calsnap.vision.chain import (
        VisionResult,
        VisionUnavailableError,
        analyze_image,
    )
    from calsnap.vision.google import GoogleVisionClient, GoogleVisionError
    from calsnap.vision.nvidia import NvidiaVisionClient, NvidiaVisionError

    primary = getattr(settings, "vision_provider", "google")
    # Провайдеры: Google free tier - боевой. Платный фолбэк (OpenRouter)
    # отключён по решению заказчика. NVIDIA NIM по умолчанию выключен
    # (выданный ключ отдаёт 403); включается env VISION_NVIDIA=1.
    order = [primary] + [p for p in ("google",) if p != primary]
    if os.getenv("VISION_CF", "").lower() in ("1", "true", "yes"):
        order.append("cloudflare")          # независимый контур (10k neurons/сутки)
    if os.getenv("VISION_OPENROUTER", "").lower() in ("1", "true", "yes"):
        order.append("openrouter")          # после перевыпуска ключа
    if os.getenv("VISION_NVIDIA", "").lower() in ("1", "true", "yes"):
        order.append("nvidia")              # только тестовый стенд

    seen: list[str] = []
    last_error = None
    for provider in dict.fromkeys(order):
        if provider == "google":
            # Primary-модель самая устойчивая: ей даём 4 попытки с
            # нарастающей паузой (free-тир Google периодически 503).
            # Остальные модели - по одной попытке (алиасы часто 503).
            models = (
                (settings.google_vision_model, 4),
                ("gemini-flash-lite-latest", 1),
                ("gemini-3.8-flash", 1),
            )
            for model, attempts in models:
                for attempt in range(1, attempts + 1):
                    label = f"google:{model}#{attempt}"
                    seen.append(label)
                    client = GoogleVisionClient(
                        api_key=settings.google_ai_studio_key, model=model)
                    try:
                        result = client.analyze(image_bytes, system_prompt)
                        return VisionResult(digest=result.digest,
                                            model=result.model)
                    except GoogleVisionError as exc:
                        last_error = exc
                        logger.warning("vision %s failed: %s", label, exc)
                        if attempt < attempts:
                            await asyncio.sleep(min(2 ** attempt, 8))
                        continue
        elif provider == "nvidia":
            label = "nvidia:llama-3.2-90b-vision"
            seen.append(label)
            try:
                result = NvidiaVisionClient().analyze(
                    image_bytes, system_prompt)
                return VisionResult(digest=result.digest,
                                    model=result.model)
            except NvidiaVisionError as exc:
                last_error = exc
                logger.warning("vision %s failed: %s", label, exc)
                continue
        elif provider == "cloudflare":
            model_id = getattr(settings, "cf_model", "")
            label = f"cloudflare:{model_id or 'default'}"
            seen.append(label)
            try:
                from calsnap.vision.cloudflare import (
                    CloudflareVisionClient,
                    CloudflareVisionError,
                )
                result = CloudflareVisionClient().analyze(
                    image_bytes, system_prompt)
                return VisionResult(digest=result.digest,
                                    model=f"cf:{result.model}")
            except CloudflareVisionError as exc:
                last_error = exc
                logger.warning("vision %s failed: %s", label, exc)
                continue
        else:
            label = "openrouter:chain"
            seen.append(label)
            try:
                return analyze_image(
                    image_bytes=image_bytes,
                    system_prompt=system_prompt,
                    client=http_client,
                    api_key=settings.openrouter_api_key,
                    chain=settings.vision_chain,
                )
            except (VisionUnavailableError, DigestError) as exc:
                last_error = exc
                logger.warning("vision %s failed: %s", label, exc)
                continue
    raise VisionUnavailableError([f"{m}: {last_error}" for m in seen])


async def analyze_photo(ctx, user_id: int, chat_id: int, message_id: int,
                        file_id: str, lang: str,
                        barcode: str | None = None) -> dict:
    settings = ctx["settings"]
    bot: Bot = ctx["bot"]
    system_prompt = load_system_prompt(lang)

    file = await bot.get_file(file_id)
    buffer = io.BytesIO()
    await bot.download_file(file.file_path, buffer)
    try:
        image_bytes = compress_jpeg(buffer.getvalue())
    except Exception as exc:  # битый файл или не-изображение
        logger.warning("photo download/compress failed for %s: %s", user_id, exc)
        await bot.edit_message_text(
            chat_id=chat_id, message_id=message_id,
            text=lang_text(lang, "photo_blurry"))
        return {"status": "failed", "reason": "download"}

    try:
        result = await _analyze_with_fallback(
            image_bytes=image_bytes,
            system_prompt=system_prompt,
            settings=settings,
            http_client=ctx["http_client"],
        )
    except VisionUnavailableError as exc:
        logger.warning("vision failed for user %s: %s", user_id, exc)
        text = lang_text(lang, "photo_vision_failed")
        await bot.edit_message_text(chat_id=chat_id,
                                    message_id=message_id, text=text)
        return {"status": "failed", "reason": str(exc)}
    except DigestError as exc:
        logger.warning("digest failed for user %s: %s", user_id, exc)
        key = "photo_not_food" if exc.code == "not_food" else "photo_blurry"
        if barcode:
            # Еды на снимке нет, а штрихкод прочитан, но не найден в базе.
            key = "barcode_not_found"
        await bot.edit_message_text(chat_id=chat_id,
                                    message_id=message_id,
                                    text=lang_text(lang, key))
        return {"status": "failed", "reason": exc.code}

    from calsnap.bot.format import render_meal_card

    repo = ctx["repo_factory"]
    async with repo() as repository:  # type: ignore[union-attr]
        meal_id = await repository.save_meal_from_digest(
            user_id=user_id,
            digest=result.digest,
            model=result.model,
            photo_file_id=file_id,
            photo_ttl_hours=PHOTO_TTL_HOURS,
            drop_photo_immediately=PHOTO_TTL_HOURS <= 0,
        )
        macros = await repository.digest_macros(meal_id)
        await repository.session.commit()
        from calsnap.bot.format import MacrosOut
        text = render_meal_card(
            result.digest,
            MacrosOut(macros["protein_g"], macros["fat_g"], macros["carbs_g"],
                      macros["alcohol_g"], 0),
            lang,
        )
    await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text)
    return {"status": "ok", "meal_id": meal_id, "model": result.model,
            "dish": result.digest.dish}


async def analyze_voice(ctx, user_id: int, chat_id: int, message_id: int,
                        file_id: str, lang: str) -> dict:
    """Голос -> текст (faster-whisper) -> дигест (цепочка vision) -> дневник."""
    settings = ctx["settings"]
    bot: Bot = ctx["bot"]

    file = await bot.get_file(file_id)
    buffer = io.BytesIO()
    await bot.download_file(file.file_path, buffer)

    from calsnap.speech.transcribe import RouterTranscriber, TranscriptionError

    try:
        transcription = RouterTranscriber().transcribe(
            buffer.getvalue(), language="ru" if lang != "en" else "en")
    except TranscriptionError as exc:
        logger.warning("asr failed for user %s: %s", user_id, exc)
        await bot.edit_message_text(chat_id=chat_id, message_id=message_id,
                                    text=lang_text(lang, "photo_unavailable"))
        return {"status": "failed", "reason": str(exc)}

    if not transcription.text:
        await bot.edit_message_text(chat_id=chat_id, message_id=message_id,
                                    text=lang_text(lang, "photo_blurry"))
        return {"status": "failed", "reason": "empty transcript"}

    from calsnap.vision.text import parse_text_meal

    try:
        digest = await parse_text_meal(
            text=transcription.text,
            lang=lang,
            api_key=settings.google_ai_studio_key,
        )
    except Exception as exc:
        logger.warning("text parse failed for user %s: %s", user_id, exc)
        await bot.edit_message_text(chat_id=chat_id, message_id=message_id,
                                    text=lang_text(lang, "photo_unavailable"))
        return {"status": "failed", "reason": f"text parse: {exc}"}

    repo = ctx["repo_factory"]
    async with repo() as repository:  # type: ignore[union-attr]
        meal_id = await repository.save_meal_from_digest(
            user_id=user_id, digest=digest, model="voice+text-chain:free",
            photo_file_id=None)
        await repository.session.commit()

    from calsnap.bot.format import MacrosOut, render_meal_card

    macros = await repository.digest_macros(meal_id)
    text = render_meal_card(digest, MacrosOut(
        protein_g=macros["protein_g"], fat_g=macros["fat_g"],
        carbs_g=macros["carbs_g"], alcohol_g=macros["alcohol_g"],
        kcal_estimate=0), lang)
    await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text)
    return {"status": "ok", "meal_id": meal_id, "transcript": transcription.text}
