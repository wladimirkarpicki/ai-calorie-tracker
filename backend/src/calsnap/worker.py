"""ARQ worker: задача анализа фото.

Скачивает фото через bot API, сжимает до 1280px (дешевле тарификация),
вызывает цепочку vision (docs/15), валидирует дигест (core.digest),
сохраняет приём и редактирует прогресс-сообщение карточкой блюда.
"""

from __future__ import annotations

import io
import logging

from aiogram import Bot

from calsnap.core.digest import DigestError
from calsnap.vision.chain import VisionUnavailableError, analyze_image
from calsnap.vision.prompt import load_system_prompt

logger = logging.getLogger(__name__)

PHOTO_TTL_HOURS = 24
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
    """Бесплатный провайдер Google AI Studio с цепочкой моделей.

    Цепочка: gemini-3.5-flash-lite -> gemini-3.8-flash ->
    gemini-flash-lite-latest (все из бесплатного тира). Каждая
    переживает 503/429 на пике. OpenRouter НЕ используется: бесплатных
    пригодных моделей там нет, платные противоречат договорённости
    (docs/15). Код цепочки OpenRouter остаётся за флагом
    VISION_PROVIDER=openrouter на случай аварий.
    """
    from calsnap.core.digest import DigestError
    from calsnap.vision.chain import (
        VisionResult,
        VisionUnavailableError,
        analyze_image,
    )
    from calsnap.vision.google import GoogleVisionClient, GoogleVisionError

    primary = getattr(settings, "vision_provider", "google")
    if primary == "openrouter":
        return analyze_image(
            image_bytes=image_bytes,
            system_prompt=system_prompt,
            client=http_client,
            api_key=settings.openrouter_api_key,
            chain=settings.vision_chain,
        )

    models = (
        settings.google_vision_model,
        "gemini-3.8-flash",
        "gemini-flash-lite-latest",
    )
    seen: list[str] = []
    last_error = None
    for model in dict.fromkeys(models):
        seen.append(model)
        client = GoogleVisionClient(api_key=settings.google_ai_studio_key,
                                    model=model)
        try:
            result = client.analyze(image_bytes, system_prompt)
            return VisionResult(digest=result.digest, model=result.model)
        except GoogleVisionError as exc:
            last_error = exc
            logger.warning("google vision %s failed: %s", model, exc)
            continue
    raise VisionUnavailableError([f"{m}: {last_error}" for m in seen])


async def analyze_photo(ctx, user_id: int, chat_id: int, message_id: int,
                        file_id: str, lang: str) -> dict:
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
    except (VisionUnavailableError, DigestError) as exc:
        logger.warning("vision failed for user %s: %s", user_id, exc)
        await bot.edit_message_text(
            chat_id=chat_id,
            message_id=message_id,
            text=lang_text(lang, "photo_unavailable"),
        )
        return {"status": "failed", "reason": str(exc)}

    from calsnap.bot.format import render_meal_card

    repo = ctx["repo_factory"]
    async with repo() as repository:  # type: ignore[union-attr]
        meal_id = await repository.save_meal_from_digest(
            user_id=user_id,
            digest=result.digest,
            model=result.model,
            photo_file_id=file_id,
            photo_ttl_hours=PHOTO_TTL_HOURS,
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
        digest = parse_text_meal(
            text=transcription.text,
            lang=lang,
            chain=settings.vision_chain,
            client=ctx["http_client"],
            api_key=settings.openrouter_api_key,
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

    from calsnap.bot.format import render_meal_card, MacrosOut

    macros = await repository.digest_macros(meal_id)
    text = render_meal_card(digest, MacrosOut(
        protein_g=macros["protein_g"], fat_g=macros["fat_g"],
        carbs_g=macros["carbs_g"], alcohol_g=macros["alcohol_g"],
        kcal_estimate=0), lang)
    await bot.edit_message_text(chat_id=chat_id, message_id=message_id, text=text)
    return {"status": "ok", "meal_id": meal_id, "transcript": transcription.text}
